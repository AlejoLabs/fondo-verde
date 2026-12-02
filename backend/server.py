from dotenv import load_dotenv
from pathlib import Path

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

from fastapi import FastAPI, APIRouter, HTTPException, Request, Response, Depends
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ReturnDocument
from bson import ObjectId
import os
import logging
import bcrypt
import jwt
import io
from datetime import datetime, timezone, timedelta
from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List, Literal
import secrets
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from pdf_generator import (
    participants_pdf, payments_pdf, cycles_pdf,
    atrasados_pdf, monthly_report_pdf, participant_statement_pdf
)

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

app = FastAPI()
api_router = APIRouter(prefix="/api")

# Rate limiting: protects login endpoints from brute-force attempts
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

JWT_ALGORITHM = "HS256"

# Si JWT_SECRET no está configurado, NO se usa una clave fija conocida (cualquiera
# podría falsificar sesiones de admin). Se genera una clave aleatoria en memoria:
# es segura, pero las sesiones se cierran cada vez que el servidor reinicia.
_JWT_SECRET = os.environ.get("JWT_SECRET", "").strip()
if not _JWT_SECRET:
    _JWT_SECRET = secrets.token_urlsafe(48)
    logging.getLogger(__name__).error(
        "JWT_SECRET no está configurado: usando una clave temporal aleatoria. "
        "Configúralo en las variables de entorno para que las sesiones no se cierren al reiniciar."
    )

def get_jwt_secret() -> str:
    return _JWT_SECRET


def parse_fecha(valor: str) -> datetime:
    """Convierte la fecha enviada por el formulario en datetime UTC.

    Una fecha sin hora ("2027-01-09") se guarda a las 12:00 UTC (7:00 a. m. en
    Colombia), así se ve el mismo día en cualquier zona horaria. Antes se
    guardaba a medianoche UTC y en Colombia se mostraba como el día anterior.
    """
    valor = valor.strip()
    if len(valor) == 10:
        d = datetime.strptime(valor, "%Y-%m-%d")
        return datetime(d.year, d.month, d.day, 12, 0, tzinfo=timezone.utc)
    fecha = datetime.fromisoformat(valor.replace('Z', '+00:00'))
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=timezone.utc)
    return fecha

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed.decode("utf-8")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))

def create_access_token(user_id: str, email: str) -> str:
    payload = {"sub": user_id, "email": email, "exp": datetime.now(timezone.utc) + timedelta(hours=24), "type": "access"}
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)

def create_refresh_token(user_id: str) -> str:
    payload = {"sub": user_id, "exp": datetime.now(timezone.utc) + timedelta(days=7), "type": "refresh"}
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)

async def get_current_user(request: Request) -> dict:
    token = request.cookies.get("access_token")
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(token, get_jwt_secret(), algorithms=[JWT_ALGORITHM])
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="Invalid token type")
        user = await db.users.find_one({"_id": ObjectId(payload["sub"])})
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        user["_id"] = str(user["_id"])
        user.pop("password_hash", None)
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str

class ParticipantLoginRequest(BaseModel):
    cedula: str

class CreateStaffRequest(BaseModel):
    email: EmailStr
    password: str
    name: str

class UpdateStaffPasswordRequest(BaseModel):
    new_password: str

class ChangeMyPasswordRequest(BaseModel):
    current_password: str
    new_password: str

class UpdateSettingsRequest(BaseModel):
    interes_rate: float
    semanas_ciclo: Optional[int] = None
    fecha_inicio_ciclo: Optional[str] = None  # ISO date string YYYY-MM-DD
    tasa_congelado: Optional[float] = None    # ganancia de quien queda congelado (0.03 = 3%)
    semanas_congelar: Optional[int] = None    # semanas sin pagar para quedar congelado

def _default_cycle_start() -> str:
    """Default cycle start = January 1 of current year (UTC), as ISO date string."""
    now = datetime.now(timezone.utc)
    return f"{now.year}-01-01"

async def get_next_participant_code() -> str:
    """Atomically generates a unique, human-friendly participant code (e.g. P0001),
    independent of the cedula so a participant can be identified before they
    provide one."""
    counter = await db.counters.find_one_and_update(
        {"_id": "participant_code"},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    seq = counter["seq"]
    return f"P{seq:04d}"

async def get_settings():
    """Returns current settings document, creating default if missing."""
    settings = await db.settings.find_one({"_id": "global"})
    if not settings:
        settings = {
            "_id": "global",
            "interes_rate": 0.12,
            "semanas_ciclo": 45,
            "fecha_inicio_ciclo": _default_cycle_start(),
            "tasa_congelado": 0.03,
            "semanas_congelar": 4,
        }
        await db.settings.insert_one(settings)
    elif not settings.get("fecha_inicio_ciclo"):
        # Backfill legacy settings docs
        fecha = _default_cycle_start()
        await db.settings.update_one({"_id": "global"}, {"$set": {"fecha_inicio_ciclo": fecha}})
        settings["fecha_inicio_ciclo"] = fecha
    # Valores por defecto para documentos creados con versiones anteriores
    settings.setdefault("semanas_ciclo", 52)
    settings.setdefault("tasa_congelado", 0.03)
    settings.setdefault("semanas_congelar", 4)
    return settings


# ============== REGLAS DEL FONDO ==============
# Estados de un participante (campos booleanos en el documento):
#   archivado  -> sacado del fondo; se conserva con sus pagos, pero no aparece ni cuenta.
#   retirado   -> pidió su ahorro antes de la fecha (sin intereses); no paga más este ciclo.
#   congelado  -> dejó de pagar N semanas; no paga más y gana tasa_congelado (3%).
#   activo     -> normal, gana interes_rate (12%).

def estado_de(p: dict) -> str:
    if p.get("archivado"):
        return "archivado"
    if p.get("retirado"):
        return "retirado"
    if p.get("congelado"):
        return "congelado"
    return "activo"

def tasa_de(p: dict, settings: dict) -> float:
    """Tasa de ganancia que le corresponde al participante según su estado."""
    if p.get("congelado"):
        return settings.get("tasa_congelado", 0.03)
    return settings["interes_rate"]

def completar_resumen(p: dict, total_pagado: float, settings: dict) -> dict:
    """Agrega al participante los totales del ciclo calculados con SU tasa."""
    rate = tasa_de(p, settings)
    p["total_pagado"] = total_pagado
    p["total_esperado"] = p.get("cuota_semanal", 0) * settings.get("semanas_ciclo", 45)
    p["interes_rate"] = rate
    p["ganancia_final"] = total_pagado * rate
    p["total_a_recibir"] = total_pagado + p["ganancia_final"]
    p["estado"] = estado_de(p)
    return p

async def totales_por_participante(filtro_fecha: Optional[dict] = None) -> dict:
    """{participante_id: total pagado} con una sola consulta (antes era una por persona)."""
    match = {"fecha": filtro_fecha} if filtro_fecha else {}
    cursor = db.payments.aggregate([
        {"$match": match},
        {"$group": {"_id": "$participante_id", "total": {"$sum": "$monto"}}},
    ])
    return {d["_id"]: d["total"] async for d in cursor}

async def mapa_por_id(coleccion, ids, campos: dict) -> dict:
    """{id_str: documento} para muchos ids en una sola consulta."""
    validos = list({ObjectId(i) for i in ids if i and ObjectId.is_valid(str(i))})
    if not validos:
        return {}
    proyeccion = {k: v for k, v in campos.items() if k != "_id"}  # el _id siempre se necesita
    docs = await coleccion.find({"_id": {"$in": validos}}, proyeccion).to_list(None)
    return {str(d["_id"]): d for d in docs}

async def recalcular_semanas(participante_id: str):
    """Recalcula semanas_cubiertas / es_abono_parcial de todos los pagos del participante."""
    participant = await db.participants.find_one({"_id": ObjectId(participante_id)})
    cuota = participant.get("cuota_semanal", 0) if participant else 0
    all_payments = await db.payments.find({"participante_id": participante_id}).sort("fecha", 1).to_list(None)
    accumulated = 0
    for p in all_payments:
        sem_antes = int(accumulated // cuota) if cuota > 0 else 0
        accumulated += p.get("monto", 0)
        sem_ahora = int(accumulated // cuota) if cuota > 0 else 0
        if sem_ahora > sem_antes:
            semanas_cubiertas = list(range(sem_antes + 1, sem_ahora + 1))
            es_abono_parcial = False
        else:
            semanas_cubiertas = [sem_antes + 1] if cuota > 0 else []
            es_abono_parcial = True
        await db.payments.update_one(
            {"_id": p["_id"]},
            {"$set": {"semanas_cubiertas": semanas_cubiertas, "es_abono_parcial": es_abono_parcial}}
        )

def semanas_transcurridas(settings: dict) -> int:
    """Semanas del ciclo ya vencidas (cada semana vence el sábado)."""
    fecha_inicio_str = settings.get("fecha_inicio_ciclo") or _default_cycle_start()
    try:
        cycle_start = datetime.strptime(fecha_inicio_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        cycle_start = datetime.strptime(_default_cycle_start(), "%Y-%m-%d").replace(tzinfo=timezone.utc)
    dias = (datetime.now(timezone.utc) - cycle_start).days
    return min(max(dias // 7, 0), settings.get("semanas_ciclo", 45))

def semanas_atrasado(p: dict, total_pagado: float, semanas_vencidas: int) -> int:
    cuota = p.get("cuota_semanal", 0)
    if cuota <= 0:
        return 0
    deuda = cuota * semanas_vencidas - total_pagado
    return max(int(deuda // cuota), 0)

def motivo_no_recibe_pagos(p: dict) -> Optional[str]:
    estado = estado_de(p)
    if estado == "archivado":
        return "Este participante está archivado: no se le pueden registrar pagos."
    if estado == "retirado":
        return "Este participante retiró su ahorro antes de la fecha: no recibe más pagos en este ciclo."
    if estado == "congelado":
        return "Este participante está congelado por dejar de pagar: no se le reciben más pagos."
    return None

async def log_audit(action: str, entity_type: str, entity_id: str, user: dict, details: dict = None):
    """Log an action to the audit collection."""
    await db.audit_logs.insert_one({
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "user_id": user.get("_id", ""),
        "user_name": user.get("name", "Sistema"),
        "user_role": user.get("role", ""),
        "details": details or {},
        "timestamp": datetime.now(timezone.utc)
    })

class CreateParticipantRequest(BaseModel):
    cedula: Optional[str] = None
    nombre: str
    cuota_semanal: float
    telefono: Optional[str] = None

class UpdateParticipantRequest(BaseModel):
    nombre: Optional[str] = None
    cuota_semanal: Optional[float] = None
    telefono: Optional[str] = None
    cedula: Optional[str] = None

MedioPago = Literal["efectivo", "transferencia"]

class CreatePaymentRequest(BaseModel):
    participante_id: str
    monto: float = Field(..., gt=0, description="El monto debe ser mayor a 0")
    fecha: Optional[str] = None
    nota: Optional[str] = None
    encargado_id: Optional[str] = None
    medio: MedioPago = "efectivo"

class UpdatePaymentRequest(BaseModel):
    monto: Optional[float] = Field(None, gt=0, description="El monto debe ser mayor a 0")
    fecha: Optional[str] = None
    nota: Optional[str] = None
    medio: Optional[MedioPago] = None

class MarkDeliveredRequest(BaseModel):
    participante_id: str
    # "final": entrega en la fecha, con la ganancia que le corresponda (12% o 3% si está congelado).
    # "anticipado": la persona pide su ahorro antes de la fecha -> sin intereses.
    tipo: Literal["final", "anticipado"] = "final"
    # Si no se envía, se calcula en el servidor (ahorro + ganancia según el tipo).
    monto_entregado: Optional[float] = Field(None, gt=0, description="El monto debe ser mayor a 0")

class CambioEstadoRequest(BaseModel):
    motivo: Optional[str] = None

@api_router.post("/auth/admin/login")
@limiter.limit("5/minute")
async def admin_login(request: Request, payload: AdminLoginRequest, response: Response):
    email = payload.email.lower()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Credenciales inválidas")
    
    user_id = str(user["_id"])
    access_token = create_access_token(user_id, email)
    refresh_token = create_refresh_token(user_id)
    
    response.set_cookie(key="access_token", value=access_token, httponly=True, secure=True, samesite="none", max_age=86400, path="/")
    response.set_cookie(key="refresh_token", value=refresh_token, httponly=True, secure=True, samesite="none", max_age=604800, path="/")
    
    return {
        "_id": user_id,
        "email": user["email"],
        "name": user.get("name", ""),
        "role": user.get("role", "staff"),
        "access_token": access_token
    }

@api_router.post("/auth/participant/login")
@limiter.limit("10/minute")
async def participant_login(request: Request, payload: ParticipantLoginRequest):
    participant = await db.participants.find_one({"cedula": payload.cedula})
    if not participant or participant.get("archivado"):
        raise HTTPException(status_code=404, detail="Participante no encontrado")

    participant_id = str(participant["_id"])
    participant["_id"] = participant_id

    payments = await db.payments.find({"participante_id": participant_id}).sort("fecha", 1).to_list(None)
    for payment in payments:
        payment["_id"] = str(payment["_id"])

    settings = await get_settings()
    participant["payments"] = payments
    completar_resumen(participant, sum(p.get("monto", 0) for p in payments), settings)
    participant["semanas_ciclo"] = settings.get("semanas_ciclo", 45)

    # Include cycle history (previous years received)
    cycles = await db.delivery_cycles.find({"participante_id": participant_id}).sort("ciclo_numero", -1).to_list(None)
    for c in cycles:
        c["_id"] = str(c["_id"])
    participant["cycles"] = cycles
    
    return participant

@api_router.post("/auth/logout")
async def logout(response: Response, current_user: dict = Depends(get_current_user)):
    response.delete_cookie(key="access_token", path="/")
    response.delete_cookie(key="refresh_token", path="/")
    return {"message": "Sesión cerrada"}

@api_router.get("/auth/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    return current_user

@api_router.post("/admin/staff")
async def create_staff(request: CreateStaffRequest, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Solo administradores pueden crear staff")
    
    email = request.email.lower()
    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=400, detail="El email ya está registrado")
    
    hashed = hash_password(request.password)
    user_doc = {
        "email": email,
        "password_hash": hashed,
        "name": request.name,
        "role": "staff",
        "created_at": datetime.now(timezone.utc)
    }
    result = await db.users.insert_one(user_doc)
    await log_audit("create", "staff", str(result.inserted_id), current_user, {"email": email, "name": request.name})
    return {"_id": str(result.inserted_id), "email": email, "name": request.name, "role": "staff"}

@api_router.get("/admin/staff")
async def get_staff(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Solo administradores pueden ver staff")
    
    staff_list = await db.users.find({"role": "staff"}, {"_id": 1, "email": 1, "name": 1, "role": 1, "created_at": 1}).to_list(None)
    for user in staff_list:
        user["_id"] = str(user["_id"])
    return staff_list

@api_router.get("/admin/encargados")
async def get_encargados(current_user: dict = Depends(get_current_user)):
    """Returns all users (admin + staff) that can be selected as 'who received' a payment."""
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    users = await db.users.find({}, {"_id": 1, "email": 1, "name": 1, "role": 1}).to_list(None)
    for user in users:
        user["_id"] = str(user["_id"])
    return users

@api_router.put("/admin/staff/{staff_id}/password")
async def update_staff_password(staff_id: str, request: UpdateStaffPasswordRequest, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Solo administradores pueden cambiar contraseñas de staff")
    
    user = await db.users.find_one({"_id": ObjectId(staff_id)})
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    if user.get("role") == "admin":
        raise HTTPException(status_code=400, detail="No se puede modificar la contraseña del administrador desde aquí")
    
    hashed = hash_password(request.new_password)
    await db.users.update_one({"_id": ObjectId(staff_id)}, {"$set": {"password_hash": hashed}})
    await log_audit("update", "staff_password", staff_id, current_user, {"target_email": user.get("email", "")})
    return {"message": "Contraseña actualizada"}

@api_router.delete("/admin/staff/{staff_id}")
async def delete_staff(staff_id: str, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Solo administradores pueden eliminar staff")
    
    user = await db.users.find_one({"_id": ObjectId(staff_id)})
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    if user.get("role") == "admin":
        raise HTTPException(status_code=400, detail="No se puede eliminar al administrador")
    
    await db.users.delete_one({"_id": ObjectId(staff_id)})
    await log_audit("delete", "staff", staff_id, current_user, {"email": user.get("email", ""), "name": user.get("name", "")})
    return {"message": "Usuario eliminado"}

@api_router.post("/auth/change-password")
async def change_my_password(request: ChangeMyPasswordRequest, current_user: dict = Depends(get_current_user)):
    user = await db.users.find_one({"_id": ObjectId(current_user["_id"])})
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    
    if not verify_password(request.current_password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Contraseña actual incorrecta")
    
    hashed = hash_password(request.new_password)
    await db.users.update_one({"_id": ObjectId(current_user["_id"])}, {"$set": {"password_hash": hashed}})
    return {"message": "Contraseña actualizada"}


@api_router.post("/admin/participants")
async def create_participant(request: CreateParticipantRequest, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    cedula = request.cedula.strip() if request.cedula and request.cedula.strip() else None
    
    if cedula:
        existing = await db.participants.find_one({"cedula": cedula})
        if existing:
            raise HTTPException(status_code=400, detail="Participante ya registrado con esa cédula")
    
    codigo = await get_next_participant_code()
    
    participant_doc = {
        "codigo": codigo,
        "nombre": request.nombre,
        "cuota_semanal": request.cuota_semanal,
        "telefono": request.telefono,
        "fecha_inicio": datetime.now(timezone.utc),
        "activo": True,
        "entregado": False
    }
    # Only store "cedula" when provided, so the unique index (partial, on
    # documents where cedula is a string) never sees duplicate nulls and
    # participants without a cedula simply can't be found/looked up until
    # one is added via update.
    if cedula:
        participant_doc["cedula"] = cedula
    
    result = await db.participants.insert_one(participant_doc)
    participant_doc["_id"] = str(result.inserted_id)
    await log_audit("create", "participant", participant_doc["_id"], current_user, {
        "nombre": request.nombre, "codigo": codigo, "cedula": cedula, "cuota_semanal": request.cuota_semanal
    })
    return participant_doc

@api_router.get("/admin/participants")
async def get_participants(current_user: dict = Depends(get_current_user), incluir_archivados: bool = False):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")

    filtro = {} if incluir_archivados else {"archivado": {"$ne": True}}
    participants = await db.participants.find(filtro, {
        "_id": 1, "codigo": 1, "cedula": 1, "nombre": 1, "cuota_semanal": 1, "telefono": 1,
        "fecha_inicio": 1, "activo": 1, "entregado": 1,
        "congelado": 1, "fecha_congelado": 1, "retirado": 1, "archivado": 1,
    }).to_list(None)

    settings = await get_settings()
    totales = await totales_por_participante()
    vencidas = semanas_transcurridas(settings)

    for participant in participants:
        participant["_id"] = str(participant["_id"])
        completar_resumen(participant, totales.get(participant["_id"], 0), settings)
        participant["semanas_atrasado"] = semanas_atrasado(participant, participant["total_pagado"], vencidas)
        participant["semanas_vencidas"] = vencidas

    return participants

@api_router.get("/admin/participants/{participant_id}")
async def get_participant_detail(participant_id: str, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    participant = await db.participants.find_one({"_id": ObjectId(participant_id)})
    if not participant:
        raise HTTPException(status_code=404, detail="Participante no encontrado")

    participant["_id"] = str(participant["_id"])
    payments = await db.payments.find({"participante_id": participant_id}).sort("fecha", 1).to_list(None)
    encargados = await mapa_por_id(db.users, [p.get("encargado_id") for p in payments], {"name": 1, "email": 1})

    for payment in payments:
        payment["_id"] = str(payment["_id"])
        enc = encargados.get(str(payment.get("encargado_id")))
        payment["encargado"] = {"name": enc["name"], "email": enc.get("email")} if enc else {"name": "Desconocido"}

    settings = await get_settings()
    participant["payments"] = payments
    completar_resumen(participant, sum(p.get("monto", 0) for p in payments), settings)
    participant["semanas_vencidas"] = semanas_transcurridas(settings)
    participant["semanas_atrasado"] = semanas_atrasado(participant, participant["total_pagado"], participant["semanas_vencidas"])
    participant["semanas_congelar"] = settings.get("semanas_congelar", 4)
    participant["tasa_congelado"] = settings.get("tasa_congelado", 0.03)
    participant["tasa_normal"] = settings["interes_rate"]

    # Include cycle history
    cycles = await db.delivery_cycles.find({"participante_id": participant_id}).sort("ciclo_numero", -1).to_list(None)
    for c in cycles:
        c["_id"] = str(c["_id"])
    participant["cycles"] = cycles
    
    return participant

@api_router.put("/admin/participants/{participant_id}")
async def update_participant(participant_id: str, request: UpdateParticipantRequest, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    update_data = {k: v for k, v in request.model_dump().items() if v is not None}
    if not update_data:
        raise HTTPException(status_code=400, detail="No hay datos para actualizar")

    if "cuota_semanal" in update_data:
        if update_data["cuota_semanal"] <= 0:
            raise HTTPException(status_code=400, detail="La cuota semanal debe ser mayor a 0")
        actual = await db.participants.find_one({"_id": ObjectId(participant_id)}, {"cuota_semanal": 1})
        cambia = actual and actual.get("cuota_semanal") != update_data["cuota_semanal"]
        if cambia and await db.payments.count_documents({"participante_id": participant_id}, limit=1):
            raise HTTPException(
                status_code=400,
                detail="La cuota semanal es fija durante el ciclo: no se puede cambiar porque ya tiene pagos registrados."
            )

    if "cedula" in update_data:
        cedula = update_data["cedula"].strip() if update_data["cedula"] else ""
        if not cedula:
            raise HTTPException(status_code=400, detail="La cédula no puede quedar vacía")
        existing = await db.participants.find_one({"cedula": cedula})
        if existing and str(existing["_id"]) != participant_id:
            raise HTTPException(status_code=400, detail="Esa cédula ya está registrada para otro participante")
        update_data["cedula"] = cedula
    
    result = await db.participants.update_one({"_id": ObjectId(participant_id)}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    
    await log_audit("update", "participant", participant_id, current_user, {"changes": update_data})
    return {"message": "Participante actualizado"}

async def _cambiar_estado(participant_id: str, current_user: dict, cambios: dict, accion: str,
                          motivo: Optional[str] = None, validar=None):
    """Aplica un cambio de estado (solo admin) y lo deja en la auditoría."""
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Solo administradores pueden cambiar el estado de un participante")
    if not ObjectId.is_valid(participant_id):
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    participant = await db.participants.find_one({"_id": ObjectId(participant_id)})
    if not participant:
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    if validar:
        validar(participant)
    await db.participants.update_one({"_id": participant["_id"]}, {"$set": cambios})
    await log_audit(accion, "participant", participant_id, current_user, {
        "nombre": participant.get("nombre", ""), "motivo": motivo,
    })
    participant.update(cambios)
    return {"message": "Estado actualizado", "estado": estado_de(participant)}

@api_router.delete("/admin/participants/{participant_id}")
async def delete_participant(participant_id: str, current_user: dict = Depends(get_current_user)):
    """Ya no borra: archiva. El participante y sus pagos se conservan y se pueden restaurar."""
    return await _cambiar_estado(participant_id, current_user,
                                 {"archivado": True, "fecha_archivado": datetime.now(timezone.utc)}, "archive")

@api_router.post("/admin/participants/{participant_id}/archivar")
async def archivar_participant(participant_id: str, body: CambioEstadoRequest = CambioEstadoRequest(),
                               current_user: dict = Depends(get_current_user)):
    return await _cambiar_estado(participant_id, current_user,
                                 {"archivado": True, "fecha_archivado": datetime.now(timezone.utc)}, "archive", body.motivo)

@api_router.post("/admin/participants/{participant_id}/restaurar")
async def restaurar_participant(participant_id: str, current_user: dict = Depends(get_current_user)):
    return await _cambiar_estado(participant_id, current_user, {"archivado": False}, "restore")

@api_router.post("/admin/participants/{participant_id}/congelar")
async def congelar_participant(participant_id: str, body: CambioEstadoRequest = CambioEstadoRequest(),
                               current_user: dict = Depends(get_current_user)):
    def validar(p):
        if p.get("archivado") or p.get("retirado"):
            raise HTTPException(status_code=400, detail="Solo se puede congelar a un participante activo")
    return await _cambiar_estado(participant_id, current_user,
                                 {"congelado": True, "fecha_congelado": datetime.now(timezone.utc)},
                                 "freeze", body.motivo, validar)

@api_router.post("/admin/participants/{participant_id}/descongelar")
async def descongelar_participant(participant_id: str, body: CambioEstadoRequest = CambioEstadoRequest(),
                                  current_user: dict = Depends(get_current_user)):
    return await _cambiar_estado(participant_id, current_user, {"congelado": False}, "unfreeze", body.motivo)

@api_router.post("/admin/participants/{participant_id}/reactivar")
async def reactivar_participant(participant_id: str, current_user: dict = Depends(get_current_user)):
    """Para un nuevo ciclo: quien se retiró o quedó congelado vuelve a participar."""
    return await _cambiar_estado(participant_id, current_user,
                                 {"retirado": False, "congelado": False, "fecha_inicio": datetime.now(timezone.utc)},
                                 "reactivate")

@api_router.post("/admin/payments")
async def create_payment(request: CreatePaymentRequest, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    if not ObjectId.is_valid(request.participante_id):
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    participant = await db.participants.find_one({"_id": ObjectId(request.participante_id)})
    if not participant:
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    motivo = motivo_no_recibe_pagos(participant)
    if motivo:
        raise HTTPException(status_code=400, detail=motivo)

    # Calculate weeks covered based on accumulated payments
    cuota = participant.get("cuota_semanal", 0)
    previous_payments = await db.payments.find({"participante_id": request.participante_id}).to_list(None)
    total_anterior = sum(p.get("monto", 0) for p in previous_payments)
    total_nuevo = total_anterior + request.monto
    
    semanas_cubiertas = []
    es_abono_parcial = False
    if cuota > 0:
        sem_antes = int(total_anterior // cuota)
        sem_ahora = int(total_nuevo // cuota)
        if sem_ahora > sem_antes:
            semanas_cubiertas = list(range(sem_antes + 1, sem_ahora + 1))
        else:
            # Partial payment - doesn't complete a new week
            es_abono_parcial = True
            semanas_cubiertas = [sem_antes + 1]
    
    # Parse fecha (date the payment was received) or use today
    fecha_pago = datetime.now(timezone.utc)
    if request.fecha:
        try:
            fecha_pago = parse_fecha(request.fecha)
        except (ValueError, AttributeError):
            raise HTTPException(status_code=400, detail="Fecha del pago inválida")
    
    payment_doc = {
        "participante_id": request.participante_id,
        "monto": request.monto,
        "semanas_cubiertas": semanas_cubiertas,
        "es_abono_parcial": es_abono_parcial,
        "encargado_id": request.encargado_id if request.encargado_id else current_user["_id"],
        "fecha": fecha_pago,
        "nota": request.nota,
        "medio": request.medio,
    }
    result = await db.payments.insert_one(payment_doc)
    payment_doc["_id"] = str(result.inserted_id)
    payment_doc["fecha"] = fecha_pago.isoformat()
    await log_audit("create", "payment", payment_doc["_id"], current_user, {
        "participante_id": request.participante_id,
        "participante_nombre": participant.get("nombre", ""),
        "monto": request.monto,
        "encargado_id": payment_doc["encargado_id"]
    })
    return payment_doc

@api_router.get("/admin/payments")
async def get_all_payments(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    payments = await db.payments.find({}).to_list(None)
    participantes = await mapa_por_id(db.participants, [p.get("participante_id") for p in payments], {"nombre": 1, "cedula": 1})
    encargados = await mapa_por_id(db.users, [p.get("encargado_id") for p in payments], {"name": 1})

    for payment in payments:
        payment["_id"] = str(payment["_id"])
        part = participantes.get(str(payment.get("participante_id")))
        payment["participante"] = {"nombre": part.get("nombre"), "cedula": part.get("cedula")} if part else {"nombre": "Desconocido"}
        enc = encargados.get(str(payment.get("encargado_id")))
        payment["encargado"] = {"name": enc["name"]} if enc else {"name": "Desconocido"}

    return payments

@api_router.put("/admin/payments/{payment_id}")
async def update_payment(payment_id: str, request: UpdatePaymentRequest, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    payment = await db.payments.find_one({"_id": ObjectId(payment_id)})
    if not payment:
        raise HTTPException(status_code=404, detail="Pago no encontrado")
    
    update_data = {}
    if request.monto is not None:
        update_data["monto"] = request.monto
    if request.fecha is not None:
        try:
            update_data["fecha"] = parse_fecha(request.fecha)
        except (ValueError, AttributeError):
            raise HTTPException(status_code=400, detail="Fecha del pago inválida")
    if request.nota is not None:
        update_data["nota"] = request.nota
    if request.medio is not None:
        update_data["medio"] = request.medio

    if not update_data:
        raise HTTPException(status_code=400, detail="No hay datos para actualizar")

    await db.payments.update_one({"_id": ObjectId(payment_id)}, {"$set": update_data})

    # Si cambió el monto o la fecha (el orden), recalcular las semanas cubiertas
    if request.monto is not None or request.fecha is not None:
        await recalcular_semanas(payment["participante_id"])

    await log_audit("update", "payment", payment_id, current_user, {"changes": update_data, "monto_anterior": payment.get("monto", 0)})
    return {"message": "Pago actualizado"}

@api_router.delete("/admin/payments/{payment_id}")
async def delete_payment(payment_id: str, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    payment = await db.payments.find_one({"_id": ObjectId(payment_id)})
    if not payment:
        raise HTTPException(status_code=404, detail="Pago no encontrado")
    
    participante_id = payment["participante_id"]
    await db.payments.delete_one({"_id": ObjectId(payment_id)})
    await recalcular_semanas(participante_id)

    await log_audit("delete", "payment", payment_id, current_user, {
        "monto": payment.get("monto", 0),
        "participante_id": participante_id
    })
    return {"message": "Pago eliminado"}

@api_router.post("/admin/mark-delivered")
async def mark_delivered(request: MarkDeliveredRequest, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Solo administradores pueden marcar entrega")
    
    if not ObjectId.is_valid(request.participante_id):
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    participant = await db.participants.find_one({"_id": ObjectId(request.participante_id)})
    if not participant:
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    if participant.get("archivado"):
        raise HTTPException(status_code=400, detail="El participante está archivado. Restáuralo antes de registrar una entrega.")
    if participant.get("retirado"):
        raise HTTPException(status_code=400, detail="Este participante ya retiró su ahorro en este ciclo.")

    # Get all current payments
    payments = await db.payments.find({"participante_id": request.participante_id}).sort("fecha", 1).to_list(None)
    if not payments:
        raise HTTPException(status_code=400, detail="El participante no tiene pagos en este ciclo: no hay nada que entregar.")
    encargados = await mapa_por_id(db.users, [p.get("encargado_id") for p in payments], {"name": 1, "email": 1})

    # Snapshot of payments for the cycle history
    payments_snapshot = []
    for p in payments:
        enc = encargados.get(str(p.get("encargado_id")))
        payments_snapshot.append({
            "monto": p.get("monto", 0),
            "fecha": p.get("fecha"),
            "semanas_cubiertas": p.get("semanas_cubiertas", []),
            "es_abono_parcial": p.get("es_abono_parcial", False),
            "encargado": {"name": enc["name"], "email": enc.get("email")} if enc else {"name": "Desconocido"},
            "nota": p.get("nota"),
            "medio": p.get("medio", "efectivo"),
        })

    total_pagado = sum(p.get("monto", 0) for p in payments)
    settings = await get_settings()
    # Retiro anticipado: sin intereses. Entrega final: 12%, o 3% si está congelado.
    rate = 0.0 if request.tipo == "anticipado" else tasa_de(participant, settings)
    ganancia = total_pagado * rate
    monto_entregado = request.monto_entregado if request.monto_entregado is not None else total_pagado + ganancia

    # Determine cycle number
    last_cycle = await db.delivery_cycles.find_one(
        {"participante_id": request.participante_id},
        sort=[("ciclo_numero", -1)]
    )
    cycle_number = (last_cycle["ciclo_numero"] + 1) if last_cycle else 1
    
    # Create delivery cycle record
    cycle_doc = {
        "participante_id": request.participante_id,
        "ciclo_numero": cycle_number,
        "total_pagado": total_pagado,
        "ganancia": ganancia,
        "interes_rate_usado": rate,
        "monto_entregado": monto_entregado,
        "tipo_entrega": request.tipo,
        "estaba_congelado": bool(participant.get("congelado")),
        "fecha_entrega": datetime.now(timezone.utc),
        "fecha_inicio_ciclo": participant.get("fecha_inicio", datetime.now(timezone.utc)),
        "cuota_semanal_ciclo": participant.get("cuota_semanal", 0),
        "entregado_por": current_user.get("name", "Admin"),
        "entregado_por_id": current_user["_id"],
        "num_pagos": len(payments_snapshot),
        "payments_snapshot": payments_snapshot
    }
    await db.delivery_cycles.insert_one(cycle_doc)
    
    # Delete current payments (they're now archived in the cycle)
    await db.payments.delete_many({"participante_id": request.participante_id})
    
    # Reset participant for new cycle.
    # Entrega final: queda listo (y descongelado) para el siguiente ciclo.
    # Retiro anticipado: queda "retirado" y no recibe más pagos hasta que el admin lo reactive.
    cambios = {
        "entregado": False,
        "fecha_inicio": datetime.now(timezone.utc),
        "ciclo_actual": cycle_number + 1,
        "congelado": False,
        "retirado": request.tipo == "anticipado",
    }
    if request.tipo == "anticipado":
        cambios["fecha_retiro"] = datetime.now(timezone.utc)
    await db.participants.update_one({"_id": ObjectId(request.participante_id)}, {"$set": cambios})

    await log_audit("deliver", "cycle", str(cycle_doc.get("_id", "")), current_user, {
        "participante_id": request.participante_id,
        "participante_nombre": participant.get("nombre", ""),
        "ciclo_numero": cycle_number,
        "tipo_entrega": request.tipo,
        "monto_entregado": monto_entregado,
        "total_pagado": total_pagado,
        "tasa": rate,
        "ganancia": ganancia
    })

    mensaje = ("Retiro anticipado registrado (sin intereses)" if request.tipo == "anticipado"
               else "Entrega registrada y nuevo ciclo iniciado")
    return {"message": mensaje, "ciclo_numero": cycle_number, "monto_entregado": monto_entregado,
            "ganancia": ganancia, "tasa": rate}

@api_router.get("/admin/cycles/{participant_id}")
async def get_participant_cycles(participant_id: str, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    cycles = await db.delivery_cycles.find({"participante_id": participant_id}).sort("ciclo_numero", -1).to_list(None)
    for c in cycles:
        c["_id"] = str(c["_id"])
    return cycles

@api_router.get("/admin/cycles")
async def get_all_cycles(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    cycles = await db.delivery_cycles.find({}).sort("fecha_entrega", -1).to_list(None)
    participantes = await mapa_por_id(db.participants, [c.get("participante_id") for c in cycles], {"nombre": 1, "cedula": 1})
    for c in cycles:
        c["_id"] = str(c["_id"])
        part = participantes.get(str(c.get("participante_id")))
        c["participante"] = {"nombre": part.get("nombre"), "cedula": part.get("cedula")} if part else {"nombre": "Eliminado", "cedula": "-"}
    return cycles

@api_router.get("/admin/stats")
async def get_stats(
    current_user: dict = Depends(get_current_user),
    desde: Optional[str] = None,
    hasta: Optional[str] = None
):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    participants = await db.participants.find({"archivado": {"$ne": True}}).to_list(None)

    # Build payment filter
    payment_filter = {}
    if desde or hasta:
        date_filter = {}
        if desde:
            try:
                d = datetime.fromisoformat(desde.replace('Z', '+00:00'))
                if d.tzinfo is None:
                    d = d.replace(tzinfo=timezone.utc)
                date_filter["$gte"] = d
            except (ValueError, AttributeError):
                pass
        if hasta:
            try:
                h = datetime.fromisoformat(hasta.replace('Z', '+00:00'))
                if h.tzinfo is None:
                    h = h.replace(tzinfo=timezone.utc)
                # Add 1 day to include the whole "hasta" day
                h = h + timedelta(days=1)
                date_filter["$lt"] = h
            except (ValueError, AttributeError):
                pass
        if date_filter:
            payment_filter["fecha"] = date_filter
    
    settings = await get_settings()
    rate = settings["interes_rate"]
    semanas = settings.get("semanas_ciclo", 45)
    totales = await totales_por_participante(payment_filter.get("fecha"))

    # Solo cuenta a los participantes no archivados; cada uno con SU tasa (12% o 3%)
    total_recaudado = 0
    ganancia_total = 0
    for p in participants:
        t = totales.get(str(p["_id"]), 0)
        total_recaudado += t
        ganancia_total += t * tasa_de(p, settings)
    total_esperado = sum(p.get("cuota_semanal", 0) * semanas for p in participants if not p.get("retirado"))
    total_a_entregar = total_recaudado + ganancia_total

    return {
        "total_participantes": len(participants),
        "total_recaudado": total_recaudado,
        "total_esperado": total_esperado,
        "ganancia_total": ganancia_total,
        "total_a_entregar": total_a_entregar,
        "participantes_activos": len([p for p in participants if estado_de(p) == "activo"]),
        "participantes_congelados": len([p for p in participants if estado_de(p) == "congelado"]),
        "participantes_retirados": len([p for p in participants if estado_de(p) == "retirado"]),
        "interes_rate": rate,
        "tasa_congelado": settings.get("tasa_congelado", 0.03),
        "semanas_ciclo": semanas
    }

@api_router.get("/participant/{cedula}/pdf")
async def participant_pdf_public(cedula: str):
    """Public PDF download by cedula (same auth model as participant view)."""
    participant = await db.participants.find_one({"cedula": cedula})
    if not participant or participant.get("archivado"):
        raise HTTPException(status_code=404, detail="Participante no encontrado")

    participant_id = str(participant["_id"])
    participant["_id"] = participant_id

    payments = await db.payments.find({"participante_id": participant_id}).sort("fecha", 1).to_list(None)
    encargados = await mapa_por_id(db.users, [p.get("encargado_id") for p in payments], {"name": 1})
    for payment in payments:
        payment["_id"] = str(payment["_id"])
        enc = encargados.get(str(payment.get("encargado_id")))
        payment["encargado"] = {"name": enc["name"]} if enc else {"name": "-"}

    settings = await get_settings()
    participant["payments"] = payments
    completar_resumen(participant, sum(p.get("monto", 0) for p in payments), settings)

    cycles = await db.delivery_cycles.find({"participante_id": participant_id}).sort("ciclo_numero", -1).to_list(None)
    for c in cycles:
        c["_id"] = str(c["_id"])
    participant["cycles"] = cycles
    
    buf = participant_statement_pdf(participant, settings)
    return pdf_response(buf, f"estado_cuenta_{cedula}.pdf")

# ============== SETTINGS ==============
@api_router.get("/admin/settings")
async def get_admin_settings(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    settings = await get_settings()
    settings.pop("_id", None)
    return settings

@api_router.put("/admin/settings")
async def update_settings(request: UpdateSettingsRequest, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Solo administradores pueden cambiar configuración")
    if request.interes_rate < 0 or request.interes_rate > 1:
        raise HTTPException(status_code=400, detail="La tasa debe estar entre 0 y 1 (ej: 0.12 = 12%)")
    
    update = {"interes_rate": request.interes_rate}
    if request.semanas_ciclo is not None:
        if request.semanas_ciclo < 1 or request.semanas_ciclo > 104:
            raise HTTPException(status_code=400, detail="Semanas debe estar entre 1 y 104")
        update["semanas_ciclo"] = request.semanas_ciclo
    if request.fecha_inicio_ciclo is not None:
        # Validate format YYYY-MM-DD
        try:
            datetime.strptime(request.fecha_inicio_ciclo, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(status_code=400, detail="Fecha de inicio inválida. Formato esperado: YYYY-MM-DD")
        update["fecha_inicio_ciclo"] = request.fecha_inicio_ciclo
    if request.tasa_congelado is not None:
        if request.tasa_congelado < 0 or request.tasa_congelado > 1:
            raise HTTPException(status_code=400, detail="La tasa de congelados debe estar entre 0 y 1 (ej: 0.03 = 3%)")
        update["tasa_congelado"] = request.tasa_congelado
    if request.semanas_congelar is not None:
        if request.semanas_congelar < 1 or request.semanas_congelar > 52:
            raise HTTPException(status_code=400, detail="Las semanas para congelar deben estar entre 1 y 52")
        update["semanas_congelar"] = request.semanas_congelar

    await db.settings.update_one({"_id": "global"}, {"$set": update}, upsert=True)
    await log_audit("update", "settings", "global", current_user, {"new_values": update})
    return {"message": "Configuración actualizada", **update}

# ============== AUDIT LOGS ==============
@api_router.get("/admin/audit-logs")
async def get_audit_logs(
    current_user: dict = Depends(get_current_user),
    limit: int = 200,
    entity_type: Optional[str] = None
):
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Solo administradores pueden ver auditoría")
    
    query = {}
    if entity_type:
        query["entity_type"] = entity_type
    
    logs = await db.audit_logs.find(query).sort("timestamp", -1).limit(limit).to_list(limit)
    for log in logs:
        log["_id"] = str(log["_id"])
    return logs

# ============== ATRASADOS ==============
@api_router.get("/admin/atrasados")
async def get_atrasados(
    current_user: dict = Depends(get_current_user),
    min_semanas: int = 1
):
    """
    Returns participants who are behind on payments.

    Calculation:
    - weeks_elapsed = floor((today - cycle_start_date) / 7), capped at semanas_ciclo
      cycle_start_date is the GLOBAL cycle start date configured in settings.
      Rationale: all participants owe from the global cycle start, regardless of when
      they registered. People who join mid-cycle are still expected to catch up.
    - expected_so_far = cuota_semanal * weeks_elapsed
    - debt = expected_so_far - total_paid
    - A participant is "atrasado" if debt >= (cuota_semanal * min_semanas)
      i.e. they are missing at least `min_semanas` full weekly contributions.
      Default min_semanas=1 means: shown only when they owe a complete week or more.

    Severity:
    - leve: 1 week behind
    - moderado: 2-3 weeks behind
    - grave: 4+ weeks behind (semanas_congelar) -> "para_congelar": el admin decide congelarlo.

    Los participantes congelados, retirados o archivados no aparecen.
    """
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")

    settings = await get_settings()
    fecha_inicio_str = settings.get("fecha_inicio_ciclo") or _default_cycle_start()
    semanas_congelar = settings.get("semanas_congelar", 4)
    weeks_elapsed_global = semanas_transcurridas(settings)

    participants = await db.participants.find({
        "archivado": {"$ne": True}, "retirado": {"$ne": True}, "congelado": {"$ne": True}
    }).to_list(None)
    totales = await totales_por_participante()
    atrasados = []

    # If the cycle hasn't started yet, return empty
    if weeks_elapsed_global == 0:
        return {
            "total_atrasados": 0,
            "deuda_total": 0,
            "por_severidad": {"grave": 0, "moderado": 0, "leve": 0},
            "min_semanas_aplicado": min_semanas,
            "fecha_inicio_ciclo": fecha_inicio_str,
            "semanas_transcurridas": 0,
            "atrasados": []
        }

    for p in participants:
        pid = str(p["_id"])
        cuota = p.get("cuota_semanal", 0)
        if cuota <= 0:
            continue
        # Skip participants who already received their payout this cycle
        if p.get("entregado"):
            continue
        # Skip inactive participants
        if p.get("activo") is False:
            continue

        total_pagado = totales.get(pid, 0)
        total_esperado_a_la_fecha = cuota * weeks_elapsed_global
        deuda = total_esperado_a_la_fecha - total_pagado

        # Tolerance: only consider atrasado when missing at least min_semanas full weeks
        if deuda < (cuota * min_semanas):
            continue

        semanas_atrasado = int(deuda // cuota)

        if semanas_atrasado >= semanas_congelar:
            severidad = "grave"
        elif semanas_atrasado >= 2:
            severidad = "moderado"
        else:
            severidad = "leve"

        atrasados.append({
            "_id": pid,
            "cedula": p.get("cedula"),
            "codigo": p.get("codigo"),
            "nombre": p["nombre"],
            "telefono": p.get("telefono"),
            "cuota_semanal": cuota,
            "semanas_transcurridas": weeks_elapsed_global,
            "semanas_atrasado": semanas_atrasado,
            "total_pagado": total_pagado,
            "total_esperado": total_esperado_a_la_fecha,
            "deuda": deuda,
            "severidad": severidad,
            "para_congelar": semanas_atrasado >= semanas_congelar,
        })

    atrasados.sort(key=lambda x: x["deuda"], reverse=True)
    return {
        "total_atrasados": len(atrasados),
        "deuda_total": sum(a["deuda"] for a in atrasados),
        "por_severidad": {
            "grave": sum(1 for a in atrasados if a["severidad"] == "grave"),
            "moderado": sum(1 for a in atrasados if a["severidad"] == "moderado"),
            "leve": sum(1 for a in atrasados if a["severidad"] == "leve"),
        },
        "min_semanas_aplicado": min_semanas,
        "fecha_inicio_ciclo": fecha_inicio_str,
        "semanas_transcurridas": weeks_elapsed_global,
        "semanas_congelar": semanas_congelar,
        "para_congelar": sum(1 for a in atrasados if a["para_congelar"]),
        "atrasados": atrasados
    }

# ============== EXPORT PDF ==============
def pdf_response(buf: io.BytesIO, filename: str):
    from fastapi.responses import StreamingResponse
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )

@api_router.get("/admin/export/participants")
async def export_participants(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    settings = await get_settings()
    participants = await db.participants.find({"archivado": {"$ne": True}}).to_list(None)
    totales = await totales_por_participante()
    enriched = []
    for p in participants:
        resumen = completar_resumen(dict(p), totales.get(str(p["_id"]), 0), settings)
        enriched.append({
            "cedula": p.get("cedula", ""),
            "nombre": p.get("nombre", "") + ("" if resumen["estado"] == "activo" else f" ({resumen['estado']})"),
            "telefono": p.get("telefono") or "",
            "cuota_semanal": p.get("cuota_semanal", 0),
            "total_pagado": resumen["total_pagado"],
            "ganancia_final": resumen["ganancia_final"],
            "total_a_recibir": resumen["total_a_recibir"],
        })
    
    buf = participants_pdf(enriched, settings)
    return pdf_response(buf, "participantes.pdf")

@api_router.get("/admin/export/payments")
async def export_payments(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    payments = await db.payments.find({}).sort("fecha", -1).to_list(None)
    participantes = await mapa_por_id(db.participants, [p.get("participante_id") for p in payments], {"_id": 0, "nombre": 1, "cedula": 1})
    encargados = await mapa_por_id(db.users, [p.get("encargado_id") for p in payments], {"_id": 0, "name": 1})
    enriched = []
    for pm in payments:
        participant = participantes.get(str(pm.get("participante_id")))
        encargado = encargados.get(str(pm.get("encargado_id")))
        enriched.append({
            "fecha": pm.get("fecha"),
            "monto": pm.get("monto", 0),
            "semanas_cubiertas": pm.get("semanas_cubiertas", []),
            "es_abono_parcial": pm.get("es_abono_parcial", False),
            "participante": participant or {"nombre": "Eliminado", "cedula": "-"},
            "encargado": encargado or {"name": "Desconocido"},
        })
    
    buf = payments_pdf(enriched)
    return pdf_response(buf, "pagos.pdf")

@api_router.get("/admin/export/cycles")
async def export_cycles(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    cycles = await db.delivery_cycles.find({}).sort("fecha_entrega", -1).to_list(None)
    participantes = await mapa_por_id(db.participants, [c.get("participante_id") for c in cycles], {"_id": 0, "nombre": 1, "cedula": 1})
    enriched = []
    for c in cycles:
        participant = participantes.get(str(c.get("participante_id")))
        enriched.append({
            "fecha_entrega": c.get("fecha_entrega"),
            "ciclo_numero": c.get("ciclo_numero", 1),
            "total_pagado": c.get("total_pagado", 0),
            "ganancia": c.get("ganancia", 0),
            "monto_entregado": c.get("monto_entregado", 0),
            "entregado_por": c.get("entregado_por", ""),
            "participante": participant or {"nombre": "Eliminado", "cedula": "-"},
        })
    
    buf = cycles_pdf(enriched)
    return pdf_response(buf, "historial_entregas.pdf")

@api_router.get("/admin/export/atrasados")
async def export_atrasados(current_user: dict = Depends(get_current_user)):
    data = await get_atrasados(current_user)
    buf = atrasados_pdf(data)
    return pdf_response(buf, "atrasados.pdf")

@api_router.get("/admin/export/monthly")
async def export_monthly(
    current_user: dict = Depends(get_current_user),
    year: int = None,
    month: int = None
):
    data = await get_monthly_report(current_user, year, month)
    buf = monthly_report_pdf(data)
    return pdf_response(buf, f"reporte_{data['year']}_{data['month']:02d}.pdf")

@api_router.get("/admin/export/participant/{participant_id}")
async def export_participant_statement(participant_id: str, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    participant = await get_participant_detail(participant_id, current_user)
    settings = await get_settings()
    buf = participant_statement_pdf(participant, settings)
    return pdf_response(buf, f"estado_cuenta_{participant.get('cedula', participant_id)}.pdf")

# ============== REPORTE MENSUAL ==============
@api_router.get("/admin/reports/monthly")
async def get_monthly_report(
    current_user: dict = Depends(get_current_user),
    year: int = None,
    month: int = None
):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    now = datetime.now(timezone.utc)
    if year is None:
        year = now.year
    if month is None:
        month = now.month
    
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    if month == 12:
        end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        end = datetime(year, month + 1, 1, tzinfo=timezone.utc)
    
    payments = await db.payments.find({"fecha": {"$gte": start, "$lt": end}}).sort("fecha", 1).to_list(None)
    
    total_mes = 0
    pagos_detalle = []
    encargados_count = {}
    participantes_unicos = set()
    
    participantes = await mapa_por_id(db.participants, [p.get("participante_id") for p in payments], {"_id": 0, "nombre": 1, "cedula": 1})
    encargados = await mapa_por_id(db.users, [p.get("encargado_id") for p in payments], {"_id": 0, "name": 1})
    for pm in payments:
        total_mes += pm.get("monto", 0)
        participant = participantes.get(str(pm.get("participante_id")))
        encargado = encargados.get(str(pm.get("encargado_id")))
        enc_name = encargado["name"] if encargado else "Desconocido"
        encargados_count[enc_name] = encargados_count.get(enc_name, 0) + pm.get("monto", 0)
        if pm.get("participante_id"):
            participantes_unicos.add(pm["participante_id"])
        pagos_detalle.append({
            "fecha": pm.get("fecha").isoformat() if pm.get("fecha") else "",
            "participante": participant["nombre"] if participant else "Eliminado",
            "cedula": participant.get("cedula", "-") if participant else "-",
            "monto": pm.get("monto", 0),
            "encargado": enc_name,
            "medio": pm.get("medio", "efectivo")
        })
    
    # Cycles delivered this month
    cycles_mes = await db.delivery_cycles.find({"fecha_entrega": {"$gte": start, "$lt": end}}).to_list(None)
    total_entregado_mes = sum(c.get("monto_entregado", 0) for c in cycles_mes)
    
    return {
        "year": year,
        "month": month,
        "total_recaudado": total_mes,
        "num_pagos": len(payments),
        "participantes_que_pagaron": len(participantes_unicos),
        "encargados_resumen": [{"nombre": k, "monto_recaudado": v} for k, v in sorted(encargados_count.items(), key=lambda x: -x[1])],
        "entregas_realizadas": len(cycles_mes),
        "total_entregado": total_entregado_mes,
        "pagos_detalle": pagos_detalle
    }

app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=[os.environ.get("FRONTEND_URL", "http://localhost:3000")],
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("startup")
async def startup_event():
    await db.users.create_index("email", unique=True)
    # Partial unique index: only enforces uniqueness on documents where
    # "cedula" is present and is a string, so participants without a cedula
    # (field omitted) never collide with each other.
    try:
        await db.participants.create_index(
            "cedula",
            unique=True,
            partialFilterExpression={"cedula": {"$type": "string"}},
        )
    except Exception:
        # A plain unique index on "cedula" may already exist from a previous
        # run (before cedula became optional) — replace it with the partial one.
        await db.participants.drop_index("cedula_1")
        await db.participants.create_index(
            "cedula",
            unique=True,
            partialFilterExpression={"cedula": {"$type": "string"}},
        )
    await db.participants.create_index("codigo", unique=True, sparse=True)
    await db.payments.create_index("participante_id")
    
    # Backfill: assign a codigo to any pre-existing participant that doesn't have one
    async for p in db.participants.find({"codigo": {"$exists": False}}):
        new_codigo = await get_next_participant_code()
        await db.participants.update_one({"_id": p["_id"]}, {"$set": {"codigo": new_codigo}})
    
    # Pagos antiguos guardados a medianoche UTC (se veían como el día anterior en
    # Colombia): se pasan a las 12:00 UTC del mismo día. Es idempotente.
    medianoche = {"$and": [
        {"$eq": [{"$type": "$fecha"}, "date"]},
        {"$eq": [{"$hour": "$fecha"}, 0]},
        {"$eq": [{"$minute": "$fecha"}, 0]},
        {"$eq": [{"$second": "$fecha"}, 0]},
        {"$eq": [{"$millisecond": "$fecha"}, 0]},
    ]}
    res = await db.payments.update_many(
        {"$expr": medianoche},
        [{"$set": {"fecha": {"$add": ["$fecha", 12 * 60 * 60 * 1000]}}}]
    )
    if res.modified_count:
        logger.info(f"Fechas de pago corregidas a mediodía UTC: {res.modified_count}")

    # Usuario administrador.
    # - Solo se CREA si no existe, y solo con una ADMIN_PASSWORD configurada (nunca
    #   con una contraseña por defecto conocida).
    # - Si ya existe, NO se le cambia la contraseña al reiniciar (antes se pisaba
    #   la que el admin había cambiado desde la página). Para forzar el cambio
    #   desde Render, poner ADMIN_RESET_PASSWORD=true, reiniciar y luego quitarla.
    admin_email = os.environ.get("ADMIN_EMAIL", "admin@fondoverde.com").lower()
    admin_password = os.environ.get("ADMIN_PASSWORD", "")
    contrasena_insegura = (not admin_password) or admin_password == "admin123" or len(admin_password) < 8

    existing_admin = await db.users.find_one({"email": admin_email})
    if existing_admin is None:
        if contrasena_insegura:
            logger.error("No se creó el admin: configura ADMIN_PASSWORD (mínimo 8 caracteres, distinta de admin123).")
        else:
            await db.users.insert_one({
                "email": admin_email,
                "password_hash": hash_password(admin_password),
                "name": "Administrador",
                "role": "admin",
                "created_at": datetime.now(timezone.utc)
            })
            logger.info(f"Admin user created: {admin_email}")
    elif os.environ.get("ADMIN_RESET_PASSWORD", "").lower() == "true":
        if contrasena_insegura:
            logger.error("ADMIN_RESET_PASSWORD=true pero ADMIN_PASSWORD es insegura o falta: no se cambió.")
        else:
            await db.users.update_one(
                {"email": admin_email},
                {"$set": {"password_hash": hash_password(admin_password)}}
            )
            logger.warning("Contraseña del admin restablecida desde ADMIN_PASSWORD. Quita ADMIN_RESET_PASSWORD.")

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()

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
from collections import Counter
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from pdf_generator import (
    participants_pdf, payments_pdf, cycles_pdf,
    atrasados_pdf, monthly_report_pdf, participant_statement_pdf,
    comprobante_entrega_pdf, cierre_ciclo_pdf,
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
    semanas_congelar: Optional[int] = None    # semanas sin pagar para avisar que se puede congelar
    anio: Optional[int] = None                # ciclo a modificar (por defecto el actual)

class NuevoCicloRequest(BaseModel):
    anio: int
    semanas_ciclo: int = 45
    fecha_inicio_ciclo: Optional[str] = None  # por defecto el primer lunes del año
    interes_rate: float = 0.12
    tasa_congelado: float = 0.03
    semanas_congelar: int = 4
    copiar_participantes: bool = True         # inscribe a los del ciclo actual con su misma cuota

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

CAMPOS_CICLO = ("interes_rate", "semanas_ciclo", "fecha_inicio_ciclo", "tasa_congelado", "semanas_congelar")
DEFAULTS_CICLO = {"interes_rate": 0.12, "semanas_ciclo": 45, "tasa_congelado": 0.03, "semanas_congelar": 4}


def _inicio_por_defecto(anio: int) -> str:
    """Primer lunes del año: la semana 1 vence el sábado siguiente."""
    d = datetime(anio, 1, 1)
    while d.weekday() != 0:
        d += timedelta(days=1)
    return d.strftime("%Y-%m-%d")


async def get_settings():
    """Ajustes globales + la configuración del ciclo ACTUAL (compatibilidad con el código anterior)."""
    settings = await db.settings.find_one({"_id": "global"})
    if not settings:
        settings = {"_id": "global", **DEFAULTS_CICLO, "fecha_inicio_ciclo": _default_cycle_start()}
        await db.settings.insert_one(settings)
    anio = settings.get("ciclo_actual")
    if anio:
        ciclo = await db.ciclos.find_one({"anio": anio})
        if ciclo:
            settings.update({k: ciclo.get(k) for k in CAMPOS_CICLO if ciclo.get(k) is not None})
    settings.setdefault("fecha_inicio_ciclo", _default_cycle_start())
    for k, v in DEFAULTS_CICLO.items():
        if settings.get(k) is None:
            settings[k] = 52 if k == "semanas_ciclo" else v
    settings["ciclo_actual"] = anio or int(settings["fecha_inicio_ciclo"][:4])
    return settings


async def anio_actual() -> int:
    return (await get_settings())["ciclo_actual"]


async def config_ciclo(anio: Optional[int] = None) -> dict:
    """Configuración (semanas, inicio, tasas) del ciclo pedido; por defecto el actual."""
    settings = await get_settings()
    if anio is None or anio == settings["ciclo_actual"]:
        return {**{k: settings[k] for k in CAMPOS_CICLO}, "anio": settings["ciclo_actual"]}
    ciclo = await db.ciclos.find_one({"anio": anio})
    if not ciclo:
        raise HTTPException(status_code=404, detail=f"No existe el ciclo {anio}")
    cfg = {k: ciclo.get(k) for k in CAMPOS_CICLO}
    for k, v in DEFAULTS_CICLO.items():
        if cfg.get(k) is None:
            cfg[k] = v
    cfg["fecha_inicio_ciclo"] = cfg.get("fecha_inicio_ciclo") or _inicio_por_defecto(anio)
    cfg["anio"] = anio
    return cfg


# ============== REGLAS DEL FONDO ==============
# Cada año es un ciclo. Una persona participa en un ciclo mediante una "inscripción"
# (colección inscripciones), que guarda lo propio de ese año:
#   cuota_semanal  -> la cuota de ESE año (puede cambiar de un año a otro)
#   congelado      -> dejó de pagar y el admin lo congeló: no paga más y gana tasa_congelado (3%)
#   entregado      -> ya se le entregó su ahorro de ese año (final o anticipado sin intereses)
# Los pagos llevan el año ("anio") y NUNCA se borran al entregar.
# "archivado" es de la persona (sale de todas las listas, sin borrar nada).

def estado_de(p: dict, ins: Optional[dict]) -> str:
    if p.get("archivado"):
        return "archivado"
    if not ins:
        return "no_inscrito"
    if ins.get("entregado"):
        return "retirado" if ins.get("tipo_entrega") == "anticipado" else "entregado"
    if ins.get("congelado"):
        return "congelado"
    return "activo"

def tasa_de(ins: Optional[dict], cfg: dict) -> float:
    """Tasa de ganancia que le corresponde según su estado en ese ciclo."""
    if ins and ins.get("congelado"):
        return cfg.get("tasa_congelado", 0.03)
    return cfg["interes_rate"]

def completar_resumen(p: dict, ins: Optional[dict], total_pagado: float, cfg: dict) -> dict:
    """Agrega al participante los totales del ciclo calculados con SU tasa y SU cuota de ese año."""
    ins = ins or {}
    cuota = ins.get("cuota_semanal", 0)
    rate = tasa_de(ins, cfg)
    p["anio"] = cfg["anio"]
    p["cuota_semanal"] = cuota
    p["total_pagado"] = total_pagado
    p["total_esperado"] = cuota * cfg.get("semanas_ciclo", 45)
    p["interes_rate"] = rate
    p["ganancia_final"] = total_pagado * rate
    p["total_a_recibir"] = total_pagado + p["ganancia_final"]
    p["congelado"] = bool(ins.get("congelado"))
    p["fecha_congelado"] = ins.get("fecha_congelado")
    p["entregado"] = bool(ins.get("entregado"))
    if p["entregado"]:
        # Lo que se entregó de verdad (no se recalcula aunque cambien las tasas)
        p["interes_rate"] = ins.get("tasa_entregada", rate)
        p["ganancia_final"] = ins.get("ganancia_entregada", p["ganancia_final"])
        p["total_a_recibir"] = ins.get("monto_entregado", p["total_a_recibir"])
        p["tipo_entrega"] = ins.get("tipo_entrega", "final")
        p["fecha_entrega"] = ins.get("fecha_entrega")
        p["monto_entregado"] = ins.get("monto_entregado")
        p["tasa_especial"] = bool(ins.get("tasa_especial"))
        p["entregado_por"] = ins.get("entregado_por")
    p["estado"] = estado_de(p, ins if ins else None)
    return p

async def totales_por_participante(anio: int, filtro_fecha: Optional[dict] = None) -> dict:
    """{participante_id: total pagado en ese año} con una sola consulta."""
    match = {"anio": anio}
    if filtro_fecha:
        match["fecha"] = filtro_fecha
    cursor = db.payments.aggregate([
        {"$match": match},
        {"$group": {"_id": "$participante_id", "total": {"$sum": "$monto"}}},
    ])
    return {d["_id"]: d["total"] async for d in cursor}

async def inscripciones_de(anio: int) -> dict:
    """{participante_id: inscripción} de un año."""
    return {i["participante_id"]: i async for i in db.inscripciones.find({"anio": anio})}

async def inscripcion(participante_id: str, anio: int) -> Optional[dict]:
    return await db.inscripciones.find_one({"participante_id": participante_id, "anio": anio})

async def mapa_por_id(coleccion, ids, campos: dict) -> dict:
    """{id_str: documento} para muchos ids en una sola consulta."""
    validos = list({ObjectId(i) for i in ids if i and ObjectId.is_valid(str(i))})
    if not validos:
        return {}
    proyeccion = {k: v for k, v in campos.items() if k != "_id"}  # el _id siempre se necesita
    docs = await coleccion.find({"_id": {"$in": validos}}, proyeccion).to_list(None)
    return {str(d["_id"]): d for d in docs}

async def recalcular_semanas(participante_id: str, anio: int):
    """Recalcula semanas_cubiertas / es_abono_parcial de los pagos de ese año."""
    ins = await inscripcion(participante_id, anio)
    cuota = ins.get("cuota_semanal", 0) if ins else 0
    all_payments = await db.payments.find({"participante_id": participante_id, "anio": anio}).sort("fecha", 1).to_list(None)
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

def semanas_transcurridas(cfg: dict) -> int:
    """Semanas del ciclo ya vencidas (cada semana vence el sábado)."""
    fecha_inicio_str = cfg.get("fecha_inicio_ciclo") or _default_cycle_start()
    try:
        cycle_start = datetime.strptime(fecha_inicio_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        cycle_start = datetime.strptime(_default_cycle_start(), "%Y-%m-%d").replace(tzinfo=timezone.utc)
    dias = (datetime.now(timezone.utc) - cycle_start).days
    return min(max(dias // 7, 0), cfg.get("semanas_ciclo", 45))

def semanas_atrasado(cuota: float, total_pagado: float, semanas_vencidas: int) -> int:
    if cuota <= 0:
        return 0
    deuda = cuota * semanas_vencidas - total_pagado
    return max(int(deuda // cuota), 0)

def motivo_no_recibe_pagos(p: dict, ins: Optional[dict], anio: int) -> Optional[str]:
    estado = estado_de(p, ins)
    if estado == "archivado":
        return "Este participante está archivado: no se le pueden registrar pagos."
    if estado == "no_inscrito":
        return f"Este participante no está inscrito en el ciclo {anio}."
    if estado in ("entregado", "retirado"):
        return f"A este participante ya se le entregó su ahorro del ciclo {anio}: no recibe más pagos en ese ciclo."
    if estado == "congelado":
        return "Este participante está congelado por dejar de pagar: no se le reciben más pagos."
    return None

def anio_query(anio: Optional[int]) -> Optional[int]:
    """Valida el año que llega por la URL."""
    if anio is not None and not (2000 <= anio <= 2100):
        raise HTTPException(status_code=400, detail="Año de ciclo inválido")
    return anio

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
    cuota_semanal: float = Field(..., gt=0, description="La cuota debe ser mayor a 0")
    telefono: Optional[str] = None
    anio: Optional[int] = None  # ciclo en el que queda inscrito (por defecto el actual)

class UpdateParticipantRequest(BaseModel):
    nombre: Optional[str] = None
    cuota_semanal: Optional[float] = None
    telefono: Optional[str] = None
    cedula: Optional[str] = None
    anio: Optional[int] = None  # ciclo al que aplica la cuota (por defecto el actual)

class InscribirRequest(BaseModel):
    anio: int
    cuota_semanal: float = Field(..., gt=0, description="La cuota debe ser mayor a 0")

class ConfirmacionRequest(BaseModel):
    confirmacion: str

MedioPago = Literal["efectivo", "transferencia"]

class CreatePaymentRequest(BaseModel):
    participante_id: str
    monto: float = Field(..., gt=0, description="El monto debe ser mayor a 0")
    fecha: Optional[str] = None
    nota: Optional[str] = None
    encargado_id: Optional[str] = None
    medio: MedioPago = "efectivo"
    anio: Optional[int] = None  # ciclo del pago (por defecto el actual)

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
    # Interés con el que se entrega (0.15 = 15%). Si no se envía, el del reglamento.
    tasa: Optional[float] = Field(None, ge=0, le=1, description="La tasa debe estar entre 0 y 1 (ej: 0.15 = 15%)")
    anio: Optional[int] = None  # ciclo que se entrega (por defecto el actual)

class DeshacerEntregaRequest(BaseModel):
    participante_id: str
    anio: int
    confirmacion: str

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

async def resumen_publico(participant: dict) -> dict:
    """Lo que ve el participante: su ciclo actual (o el último en que participó) y su historial."""
    participant_id = str(participant["_id"])
    participant["_id"] = participant_id
    actual = await anio_actual()
    ins = await inscripcion(participant_id, actual)
    if not ins:
        ins = await db.inscripciones.find_one({"participante_id": participant_id}, sort=[("anio", -1)])
    anio = ins["anio"] if ins else actual
    cfg = await config_ciclo(anio)

    payments = await db.payments.find({"participante_id": participant_id, "anio": anio}).sort("fecha", 1).to_list(None)
    encargados = await mapa_por_id(db.users, [p.get("encargado_id") for p in payments], {"name": 1})
    for payment in payments:
        payment["_id"] = str(payment["_id"])
        enc = encargados.get(str(payment.get("encargado_id")))
        payment["encargado"] = {"name": enc["name"]} if enc else {"name": "-"}

    participant["payments"] = payments
    completar_resumen(participant, ins, sum(p.get("monto", 0) for p in payments), cfg)
    participant["semanas_ciclo"] = cfg.get("semanas_ciclo", 45)

    cycles = await db.delivery_cycles.find({"participante_id": participant_id}).sort("fecha_entrega", -1).to_list(None)
    for c in cycles:
        c["_id"] = str(c["_id"])
    participant["cycles"] = cycles
    return participant, cfg


@api_router.post("/auth/participant/login")
@limiter.limit("10/minute")
async def participant_login(request: Request, payload: ParticipantLoginRequest):
    participant = await db.participants.find_one({"cedula": payload.cedula})
    if not participant or participant.get("archivado"):
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    participant, _ = await resumen_publico(participant)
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


def requiere_staff(user: dict):
    if user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")

def requiere_admin(user: dict, detalle: str = "Solo administradores pueden hacer esto"):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail=detalle)

async def buscar_participante(participant_id: str) -> dict:
    if not ObjectId.is_valid(participant_id):
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    participant = await db.participants.find_one({"_id": ObjectId(participant_id)})
    if not participant:
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    return participant


# ============== CICLOS ==============
@api_router.get("/admin/ciclos")
async def listar_ciclos(current_user: dict = Depends(get_current_user)):
    requiere_staff(current_user)
    actual = await anio_actual()
    conteo = {d["_id"]: d["n"] async for d in db.inscripciones.aggregate([{"$group": {"_id": "$anio", "n": {"$sum": 1}}}])}
    ciclos = []
    async for c in db.ciclos.find().sort("anio", -1):
        cfg = await config_ciclo(c["anio"])
        ciclos.append({**cfg, "actual": c["anio"] == actual, "inscritos": conteo.get(c["anio"], 0)})
    if not any(c["actual"] for c in ciclos):
        ciclos.insert(0, {**(await config_ciclo()), "actual": True, "inscritos": conteo.get(actual, 0)})
    return ciclos

@api_router.post("/admin/ciclos")
async def nuevo_ciclo(request: NuevoCicloRequest, current_user: dict = Depends(get_current_user)):
    """Inicia un ciclo nuevo (ej. 2027): pasa a ser el actual y, si se pide, inscribe a los del ciclo anterior."""
    requiere_admin(current_user, "Solo administradores pueden iniciar un ciclo")
    anio_query(request.anio)
    if await db.ciclos.find_one({"anio": request.anio}):
        raise HTTPException(status_code=400, detail=f"El ciclo {request.anio} ya existe")
    if not (1 <= request.semanas_ciclo <= 104):
        raise HTTPException(status_code=400, detail="Semanas debe estar entre 1 y 104")
    if not (0 <= request.interes_rate <= 1 and 0 <= request.tasa_congelado <= 1):
        raise HTTPException(status_code=400, detail="Las tasas deben estar entre 0 y 1 (ej: 0.12 = 12%)")
    if not (1 <= request.semanas_congelar <= 52):
        raise HTTPException(status_code=400, detail="Las semanas para avisar deben estar entre 1 y 52")
    inicio = request.fecha_inicio_ciclo or _inicio_por_defecto(request.anio)
    try:
        datetime.strptime(inicio, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="Fecha de inicio inválida. Formato esperado: YYYY-MM-DD")

    anterior = await anio_actual()
    await db.ciclos.insert_one({
        "_id": str(request.anio), "anio": request.anio, "semanas_ciclo": request.semanas_ciclo,
        "fecha_inicio_ciclo": inicio, "interes_rate": request.interes_rate,
        "tasa_congelado": request.tasa_congelado, "semanas_congelar": request.semanas_congelar,
        "creado": datetime.now(timezone.utc), "creado_por": current_user.get("name", ""),
    })
    copiados = 0
    if request.copiar_participantes:
        archivados = {str(p["_id"]) async for p in db.participants.find({"archivado": True}, {"_id": 1})}
        nuevas = []
        async for ins in db.inscripciones.find({"anio": anterior}):
            if ins["participante_id"] in archivados:
                continue
            nuevas.append({"participante_id": ins["participante_id"], "anio": request.anio,
                           "cuota_semanal": ins.get("cuota_semanal", 0), "congelado": False, "entregado": False,
                           "creado": datetime.now(timezone.utc)})
        if nuevas:
            await db.inscripciones.insert_many(nuevas)
        copiados = len(nuevas)
    await db.settings.update_one({"_id": "global"}, {"$set": {"ciclo_actual": request.anio}}, upsert=True)
    await log_audit("create", "ciclo", str(request.anio), current_user, {"anterior": anterior, "inscritos_copiados": copiados})
    return {"message": f"Ciclo {request.anio} iniciado", "anio": request.anio, "inscritos": copiados}


# ============== PARTICIPANTES ==============
@api_router.post("/admin/participants")
async def create_participant(request: CreateParticipantRequest, current_user: dict = Depends(get_current_user)):
    requiere_staff(current_user)
    anio = anio_query(request.anio) or await anio_actual()
    await config_ciclo(anio)  # el ciclo debe existir

    cedula = request.cedula.strip() if request.cedula and request.cedula.strip() else None
    if cedula:
        existing = await db.participants.find_one({"cedula": cedula})
        if existing:
            raise HTTPException(status_code=400, detail="Participante ya registrado con esa cédula")

    codigo = await get_next_participant_code()
    participant_doc = {
        "codigo": codigo,
        "nombre": request.nombre,
        "telefono": request.telefono,
        "fecha_inicio": datetime.now(timezone.utc),
    }
    # Solo se guarda "cedula" si viene (el índice único parcial ignora a quien no la tiene).
    if cedula:
        participant_doc["cedula"] = cedula

    result = await db.participants.insert_one(participant_doc)
    pid = str(result.inserted_id)
    await db.inscripciones.insert_one({"participante_id": pid, "anio": anio, "cuota_semanal": request.cuota_semanal,
                                       "congelado": False, "entregado": False, "creado": datetime.now(timezone.utc)})
    participant_doc["_id"] = pid
    participant_doc["cuota_semanal"] = request.cuota_semanal
    participant_doc["anio"] = anio
    await log_audit("create", "participant", pid, current_user, {
        "nombre": request.nombre, "codigo": codigo, "cedula": cedula, "cuota_semanal": request.cuota_semanal, "anio": anio
    })
    return participant_doc

@api_router.get("/admin/participants")
async def get_participants(current_user: dict = Depends(get_current_user), anio: Optional[int] = None,
                           incluir_archivados: bool = False):
    """Participantes inscritos en el ciclo (año). Con incluir_archivados también los archivados
    y los que no están inscritos en ese año (para poder inscribirlos)."""
    requiere_staff(current_user)
    cfg = await config_ciclo(anio_query(anio))
    anio = cfg["anio"]
    inscritos = await inscripciones_de(anio)
    participants = await db.participants.find({}, {
        "_id": 1, "codigo": 1, "cedula": 1, "nombre": 1, "telefono": 1, "fecha_inicio": 1, "archivado": 1,
    }).to_list(None)

    totales = await totales_por_participante(anio)
    vencidas = semanas_transcurridas(cfg)
    salida = []
    for participant in participants:
        pid = str(participant["_id"])
        ins = inscritos.get(pid)
        if not incluir_archivados and (participant.get("archivado") or not ins):
            continue
        participant["_id"] = pid
        completar_resumen(participant, ins, totales.get(pid, 0), cfg)
        participant["semanas_vencidas"] = vencidas
        participant["semanas_atrasado"] = semanas_atrasado(participant["cuota_semanal"], participant["total_pagado"], vencidas)
        participant["semanas_pagadas"] = int(participant["total_pagado"] // participant["cuota_semanal"]) if participant["cuota_semanal"] else 0
        participant["completo"] = bool(ins) and participant["cuota_semanal"] > 0 and participant["total_pagado"] >= participant["total_esperado"]
        salida.append(participant)
    return salida

@api_router.get("/admin/participants/{participant_id}")
async def get_participant_detail(participant_id: str, current_user: dict = Depends(get_current_user),
                                 anio: Optional[int] = None):
    requiere_staff(current_user)
    participant = await buscar_participante(participant_id)
    cfg = await config_ciclo(anio_query(anio))
    anio = cfg["anio"]
    ins = await inscripcion(participant_id, anio)

    participant["_id"] = str(participant["_id"])
    payments = await db.payments.find({"participante_id": participant_id, "anio": anio}).sort("fecha", 1).to_list(None)
    encargados = await mapa_por_id(db.users, [p.get("encargado_id") for p in payments], {"name": 1, "email": 1})
    for payment in payments:
        payment["_id"] = str(payment["_id"])
        enc = encargados.get(str(payment.get("encargado_id")))
        payment["encargado"] = {"name": enc["name"], "email": enc.get("email")} if enc else {"name": "Desconocido"}

    participant["payments"] = payments
    completar_resumen(participant, ins, sum(p.get("monto", 0) for p in payments), cfg)
    participant["inscrito"] = ins is not None
    participant["semanas_ciclo"] = cfg.get("semanas_ciclo", 45)
    participant["semanas_vencidas"] = semanas_transcurridas(cfg)
    participant["semanas_atrasado"] = semanas_atrasado(participant["cuota_semanal"], participant["total_pagado"], participant["semanas_vencidas"])
    participant["semanas_congelar"] = cfg.get("semanas_congelar", 4)
    participant["tasa_congelado"] = cfg.get("tasa_congelado", 0.03)
    participant["tasa_normal"] = cfg["interes_rate"]

    # Años en los que ha participado (para el historial)
    anios = []
    async for i in db.inscripciones.find({"participante_id": participant_id}).sort("anio", -1):
        anios.append({"anio": i["anio"], "cuota_semanal": i.get("cuota_semanal", 0), "entregado": bool(i.get("entregado")),
                      "tipo_entrega": i.get("tipo_entrega"), "monto_entregado": i.get("monto_entregado")})
    participant["anios"] = anios

    cycles = await db.delivery_cycles.find({"participante_id": participant_id}).sort("fecha_entrega", -1).to_list(None)
    for c in cycles:
        c["_id"] = str(c["_id"])
    participant["cycles"] = cycles
    return participant

@api_router.put("/admin/participants/{participant_id}")
async def update_participant(participant_id: str, request: UpdateParticipantRequest, current_user: dict = Depends(get_current_user)):
    requiere_staff(current_user)
    participant = await buscar_participante(participant_id)
    datos = {k: v for k, v in request.model_dump().items() if v is not None and k != "anio"}
    if not datos:
        raise HTTPException(status_code=400, detail="No hay datos para actualizar")

    cambios_cuota = None
    if "cuota_semanal" in datos:
        cuota = datos.pop("cuota_semanal")
        if cuota <= 0:
            raise HTTPException(status_code=400, detail="La cuota semanal debe ser mayor a 0")
        anio = anio_query(request.anio) or await anio_actual()
        ins = await inscripcion(participant_id, anio)
        if not ins:
            raise HTTPException(status_code=400, detail=f"El participante no está inscrito en el ciclo {anio}")
        if ins.get("cuota_semanal") != cuota:
            if await db.payments.count_documents({"participante_id": participant_id, "anio": anio}, limit=1):
                raise HTTPException(
                    status_code=400,
                    detail="La cuota semanal es fija durante el ciclo: no se puede cambiar porque ya tiene pagos registrados en este ciclo."
                )
            await db.inscripciones.update_one({"_id": ins["_id"]}, {"$set": {"cuota_semanal": cuota}})
            cambios_cuota = {"anio": anio, "cuota_anterior": ins.get("cuota_semanal"), "cuota_nueva": cuota}

    if "cedula" in datos:
        cedula = datos["cedula"].strip() if datos["cedula"] else ""
        if not cedula:
            raise HTTPException(status_code=400, detail="La cédula no puede quedar vacía")
        existing = await db.participants.find_one({"cedula": cedula})
        if existing and str(existing["_id"]) != participant_id:
            raise HTTPException(status_code=400, detail="Esa cédula ya está registrada para otro participante")
        datos["cedula"] = cedula

    if datos:
        await db.participants.update_one({"_id": participant["_id"]}, {"$set": datos})
    await log_audit("update", "participant", participant_id, current_user, {"changes": datos, "cuota": cambios_cuota})
    return {"message": "Participante actualizado"}

async def _cambiar_estado(participant_id: str, current_user: dict, cambios: dict, accion: str,
                          motivo: Optional[str] = None, validar=None):
    """Archivar / restaurar (aplica a la persona en todos los años). Solo admin, queda en auditoría."""
    requiere_admin(current_user, "Solo administradores pueden cambiar el estado de un participante")
    participant = await buscar_participante(participant_id)
    if validar:
        validar(participant)
    await db.participants.update_one({"_id": participant["_id"]}, {"$set": cambios})
    await log_audit(accion, "participant", participant_id, current_user, {
        "nombre": participant.get("nombre", ""), "motivo": motivo,
    })
    return {"message": "Estado actualizado"}

async def _cambiar_inscripcion(participant_id: str, anio: Optional[int], current_user: dict, cambios: dict,
                               accion: str, motivo: Optional[str] = None, validar=None):
    """Congelar / descongelar en un ciclo. Solo admin, queda en auditoría."""
    requiere_admin(current_user, "Solo administradores pueden cambiar el estado de un participante")
    participant = await buscar_participante(participant_id)
    anio = anio_query(anio) or await anio_actual()
    ins = await inscripcion(participant_id, anio)
    if not ins:
        raise HTTPException(status_code=400, detail=f"El participante no está inscrito en el ciclo {anio}")
    if validar:
        validar(participant, ins)
    await db.inscripciones.update_one({"_id": ins["_id"]}, {"$set": cambios})
    await log_audit(accion, "participant", participant_id, current_user, {
        "nombre": participant.get("nombre", ""), "anio": anio, "motivo": motivo,
    })
    ins.update(cambios)
    return {"message": "Estado actualizado", "estado": estado_de(participant, ins)}

@api_router.delete("/admin/participants/{participant_id}")
async def delete_participant(participant_id: str, current_user: dict = Depends(get_current_user)):
    """No borra: archiva. Para borrar de verdad está POST /eliminar (pide escribir ELIMINAR)."""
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

@api_router.post("/admin/participants/{participant_id}/eliminar")
async def eliminar_participant(participant_id: str, body: ConfirmacionRequest, current_user: dict = Depends(get_current_user)):
    """Borra para siempre a la persona con todos sus pagos, inscripciones y entregas."""
    requiere_admin(current_user, "Solo administradores pueden eliminar participantes")
    if body.confirmacion.strip().upper() != "ELIMINAR":
        raise HTTPException(status_code=400, detail="Para eliminar escribe la palabra ELIMINAR")
    participant = await buscar_participante(participant_id)
    pagos = await db.payments.find({"participante_id": participant_id}, {"monto": 1, "anio": 1}).to_list(None)
    entregas = await db.delivery_cycles.count_documents({"participante_id": participant_id})
    await db.payments.delete_many({"participante_id": participant_id})
    await db.inscripciones.delete_many({"participante_id": participant_id})
    await db.delivery_cycles.delete_many({"participante_id": participant_id})
    await db.participants.delete_one({"_id": participant["_id"]})
    await log_audit("delete", "participant", participant_id, current_user, {
        "nombre": participant.get("nombre", ""), "codigo": participant.get("codigo"), "cedula": participant.get("cedula"),
        "pagos_borrados": len(pagos), "total_pagos_borrados": sum(p.get("monto", 0) for p in pagos), "entregas_borradas": entregas,
    })
    return {"message": "Participante eliminado", "pagos_borrados": len(pagos)}

@api_router.post("/admin/participants/{participant_id}/congelar")
async def congelar_participant(participant_id: str, body: CambioEstadoRequest = CambioEstadoRequest(),
                               anio: Optional[int] = None, current_user: dict = Depends(get_current_user)):
    def validar(p, ins):
        if p.get("archivado") or ins.get("entregado"):
            raise HTTPException(status_code=400, detail="Solo se puede congelar a un participante activo")
    return await _cambiar_inscripcion(participant_id, anio, current_user,
                                      {"congelado": True, "fecha_congelado": datetime.now(timezone.utc)},
                                      "freeze", body.motivo, validar)

@api_router.post("/admin/participants/{participant_id}/descongelar")
async def descongelar_participant(participant_id: str, body: CambioEstadoRequest = CambioEstadoRequest(),
                                  anio: Optional[int] = None, current_user: dict = Depends(get_current_user)):
    def validar(p, ins):
        if ins.get("entregado"):
            raise HTTPException(status_code=400, detail="Ya se le entregó su ahorro de ese ciclo")
    return await _cambiar_inscripcion(participant_id, anio, current_user, {"congelado": False}, "unfreeze", body.motivo, validar)

@api_router.post("/admin/participants/{participant_id}/inscribir")
async def inscribir_participant(participant_id: str, body: InscribirRequest, current_user: dict = Depends(get_current_user)):
    """Agrega a la persona a un ciclo (ej. alguien que vuelve en 2027) con la cuota de ese año."""
    requiere_staff(current_user)
    participant = await buscar_participante(participant_id)
    anio = anio_query(body.anio)
    await config_ciclo(anio)
    if participant.get("archivado"):
        raise HTTPException(status_code=400, detail="El participante está archivado: restáuralo primero")
    if await inscripcion(participant_id, anio):
        raise HTTPException(status_code=400, detail=f"Ya está inscrito en el ciclo {anio}")
    await db.inscripciones.insert_one({"participante_id": participant_id, "anio": anio, "cuota_semanal": body.cuota_semanal,
                                       "congelado": False, "entregado": False, "creado": datetime.now(timezone.utc)})
    await log_audit("enroll", "participant", participant_id, current_user, {"nombre": participant.get("nombre", ""), "anio": anio,
                                                                           "cuota_semanal": body.cuota_semanal})
    return {"message": f"Inscrito en el ciclo {anio}"}

@api_router.post("/admin/participants/{participant_id}/quitar-del-ciclo")
async def quitar_del_ciclo(participant_id: str, anio: Optional[int] = None, current_user: dict = Depends(get_current_user)):
    """Saca a la persona de un ciclo en el que no va a participar (solo si no tiene pagos en ese ciclo)."""
    requiere_admin(current_user, "Solo administradores pueden quitar participantes de un ciclo")
    participant = await buscar_participante(participant_id)
    anio = anio_query(anio) or await anio_actual()
    ins = await inscripcion(participant_id, anio)
    if not ins:
        raise HTTPException(status_code=400, detail=f"No está inscrito en el ciclo {anio}")
    if await db.payments.count_documents({"participante_id": participant_id, "anio": anio}, limit=1):
        raise HTTPException(status_code=400, detail="Tiene pagos en este ciclo: no se puede quitar. Si no sigue, archívalo.")
    await db.inscripciones.delete_one({"_id": ins["_id"]})
    await log_audit("unenroll", "participant", participant_id, current_user, {"nombre": participant.get("nombre", ""), "anio": anio})
    return {"message": f"Quitado del ciclo {anio}"}

@api_router.post("/admin/payments")
async def create_payment(request: CreatePaymentRequest, current_user: dict = Depends(get_current_user)):
    requiere_staff(current_user)
    participant = await buscar_participante(request.participante_id)
    anio = anio_query(request.anio) or await anio_actual()
    ins = await inscripcion(request.participante_id, anio)
    motivo = motivo_no_recibe_pagos(participant, ins, anio)
    if motivo:
        raise HTTPException(status_code=400, detail=motivo)

    # Semanas cubiertas según lo acumulado EN ESE CICLO
    cuota = ins.get("cuota_semanal", 0)
    total_anterior = (await totales_por_participante(anio)).get(request.participante_id, 0)
    total_nuevo = total_anterior + request.monto
    semanas_cubiertas = []
    es_abono_parcial = False
    if cuota > 0:
        sem_antes = int(total_anterior // cuota)
        sem_ahora = int(total_nuevo // cuota)
        if sem_ahora > sem_antes:
            semanas_cubiertas = list(range(sem_antes + 1, sem_ahora + 1))
        else:
            es_abono_parcial = True
            semanas_cubiertas = [sem_antes + 1]

    fecha_pago = datetime.now(timezone.utc)
    if request.fecha:
        try:
            fecha_pago = parse_fecha(request.fecha)
        except (ValueError, AttributeError):
            raise HTTPException(status_code=400, detail="Fecha del pago inválida")

    payment_doc = {
        "participante_id": request.participante_id,
        "anio": anio,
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
        "anio": anio,
        "monto": request.monto,
        "encargado_id": payment_doc["encargado_id"]
    })
    return payment_doc

@api_router.get("/admin/payments")
async def get_all_payments(current_user: dict = Depends(get_current_user), anio: Optional[int] = None):
    requiere_staff(current_user)
    anio = anio_query(anio) or await anio_actual()
    payments = await db.payments.find({"anio": anio}).to_list(None)
    participantes = await mapa_por_id(db.participants, [p.get("participante_id") for p in payments], {"nombre": 1, "cedula": 1})
    encargados = await mapa_por_id(db.users, [p.get("encargado_id") for p in payments], {"name": 1})

    for payment in payments:
        payment["_id"] = str(payment["_id"])
        part = participantes.get(str(payment.get("participante_id")))
        payment["participante"] = {"nombre": part.get("nombre"), "cedula": part.get("cedula")} if part else {"nombre": "Desconocido"}
        enc = encargados.get(str(payment.get("encargado_id")))
        payment["encargado"] = {"name": enc["name"]} if enc else {"name": "Desconocido"}

    return payments

async def _pago_editable(payment_id: str) -> dict:
    if not ObjectId.is_valid(payment_id):
        raise HTTPException(status_code=404, detail="Pago no encontrado")
    payment = await db.payments.find_one({"_id": ObjectId(payment_id)})
    if not payment:
        raise HTTPException(status_code=404, detail="Pago no encontrado")
    ins = await inscripcion(payment["participante_id"], payment.get("anio"))
    if ins and ins.get("entregado"):
        raise HTTPException(status_code=400, detail="Ese ciclo ya se le entregó: deshaz la entrega antes de cambiar sus pagos.")
    return payment

@api_router.put("/admin/payments/{payment_id}")
async def update_payment(payment_id: str, request: UpdatePaymentRequest, current_user: dict = Depends(get_current_user)):
    requiere_staff(current_user)
    payment = await _pago_editable(payment_id)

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

    await db.payments.update_one({"_id": payment["_id"]}, {"$set": update_data})
    if request.monto is not None or request.fecha is not None:
        await recalcular_semanas(payment["participante_id"], payment.get("anio"))

    await log_audit("update", "payment", payment_id, current_user, {"changes": update_data, "monto_anterior": payment.get("monto", 0)})
    return {"message": "Pago actualizado"}

@api_router.delete("/admin/payments/{payment_id}")
async def delete_payment(payment_id: str, current_user: dict = Depends(get_current_user)):
    requiere_staff(current_user)
    payment = await _pago_editable(payment_id)

    participante_id = payment["participante_id"]
    await db.payments.delete_one({"_id": payment["_id"]})
    await recalcular_semanas(participante_id, payment.get("anio"))

    await log_audit("delete", "payment", payment_id, current_user, {
        "monto": payment.get("monto", 0),
        "participante_id": participante_id,
        "anio": payment.get("anio"),
    })
    return {"message": "Pago eliminado"}

@api_router.post("/admin/mark-delivered")
async def mark_delivered(request: MarkDeliveredRequest, current_user: dict = Depends(get_current_user)):
    """Registra la entrega del ahorro de un ciclo. Los pagos NO se borran: la persona queda
    marcada como entregada en ese año y se sigue viendo lo que pagó y lo que recibió."""
    requiere_admin(current_user, "Solo administradores pueden marcar entrega")
    participant = await buscar_participante(request.participante_id)
    if participant.get("archivado"):
        raise HTTPException(status_code=400, detail="El participante está archivado. Restáuralo antes de registrar una entrega.")
    cfg = await config_ciclo(anio_query(request.anio))
    anio = cfg["anio"]
    ins = await inscripcion(request.participante_id, anio)
    if not ins:
        raise HTTPException(status_code=400, detail=f"El participante no está inscrito en el ciclo {anio}.")
    if ins.get("entregado"):
        raise HTTPException(status_code=400, detail=f"A este participante ya se le entregó su ahorro del ciclo {anio}.")

    payments = await db.payments.find({"participante_id": request.participante_id, "anio": anio}).sort("fecha", 1).to_list(None)
    if not payments:
        raise HTTPException(status_code=400, detail="El participante no tiene pagos en este ciclo: no hay nada que entregar.")
    encargados = await mapa_por_id(db.users, [p.get("encargado_id") for p in payments], {"name": 1, "email": 1})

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
    # Retiro anticipado: sin intereses. Entrega final: 12%, o 3% si está congelado.
    tasa_reglamento = 0.0 if request.tipo == "anticipado" else tasa_de(ins, cfg)
    # El administrador puede entregar con otro interés (ej. uno más alto a algunas personas)
    rate = request.tasa if request.tasa is not None else tasa_reglamento
    tasa_especial = abs(rate - tasa_reglamento) > 1e-9
    ganancia = total_pagado * rate
    monto_entregado = request.monto_entregado if request.monto_entregado is not None else total_pagado + ganancia
    ahora = datetime.now(timezone.utc)

    last_cycle = await db.delivery_cycles.find_one({"participante_id": request.participante_id}, sort=[("ciclo_numero", -1)])
    cycle_number = (last_cycle.get("ciclo_numero", 0) + 1) if last_cycle else 1
    cycle_doc = {
        "participante_id": request.participante_id,
        "anio": anio,
        "ciclo_numero": cycle_number,
        "total_pagado": total_pagado,
        "ganancia": ganancia,
        "interes_rate_usado": rate,
        "tasa_reglamento": tasa_reglamento,
        "tasa_especial": tasa_especial,
        "monto_entregado": monto_entregado,
        "tipo_entrega": request.tipo,
        "estaba_congelado": bool(ins.get("congelado")),
        "fecha_entrega": ahora,
        "fecha_inicio_ciclo": cfg.get("fecha_inicio_ciclo"),
        "cuota_semanal_ciclo": ins.get("cuota_semanal", 0),
        "entregado_por": current_user.get("name", "Admin"),
        "entregado_por_id": current_user["_id"],
        "num_pagos": len(payments_snapshot),
        "payments_snapshot": payments_snapshot
    }
    result = await db.delivery_cycles.insert_one(cycle_doc)
    await db.inscripciones.update_one({"_id": ins["_id"]}, {"$set": {
        "entregado": True,
        "tipo_entrega": request.tipo,
        "fecha_entrega": ahora,
        "monto_entregado": monto_entregado,
        "ganancia_entregada": ganancia,
        "tasa_entregada": rate,
        "tasa_especial": tasa_especial,
        "entregado_por": current_user.get("name", "Admin"),
        "entrega_id": str(result.inserted_id),
    }})

    await log_audit("deliver", "cycle", str(result.inserted_id), current_user, {
        "participante_id": request.participante_id,
        "participante_nombre": participant.get("nombre", ""),
        "anio": anio,
        "tipo_entrega": request.tipo,
        "monto_entregado": monto_entregado,
        "total_pagado": total_pagado,
        "tasa": rate,
        "tasa_reglamento": tasa_reglamento,
        "tasa_especial": tasa_especial,
        "ganancia": ganancia
    })
    mensaje = ("Retiro anticipado registrado (sin intereses)" if request.tipo == "anticipado"
               else "Entrega registrada")
    return {"message": mensaje, "anio": anio, "ciclo_numero": cycle_number, "monto_entregado": monto_entregado,
            "ganancia": ganancia, "tasa": rate}

@api_router.post("/admin/deshacer-entrega")
async def deshacer_entrega(request: DeshacerEntregaRequest, current_user: dict = Depends(get_current_user)):
    """Para cuando se registró una entrega por error: la persona vuelve a quedar por entregar."""
    requiere_admin(current_user, "Solo administradores pueden deshacer una entrega")
    if request.confirmacion.strip().upper() != "DESHACER":
        raise HTTPException(status_code=400, detail="Para deshacer la entrega escribe la palabra DESHACER")
    participant = await buscar_participante(request.participante_id)
    anio = anio_query(request.anio)
    ins = await inscripcion(request.participante_id, anio)
    if not ins or not ins.get("entregado"):
        raise HTTPException(status_code=400, detail=f"Este participante no tiene una entrega registrada en el ciclo {anio}.")
    await db.inscripciones.update_one({"_id": ins["_id"]}, {
        "$set": {"entregado": False},
        "$unset": {k: "" for k in ("tipo_entrega", "fecha_entrega", "monto_entregado", "ganancia_entregada",
                                   "tasa_entregada", "tasa_especial", "entregado_por", "entrega_id")},
    })
    borradas = await db.delivery_cycles.delete_many({"participante_id": request.participante_id, "anio": anio})
    await log_audit("undo_deliver", "cycle", ins.get("entrega_id", ""), current_user, {
        "participante_id": request.participante_id, "participante_nombre": participant.get("nombre", ""),
        "anio": anio, "monto_entregado": ins.get("monto_entregado"), "registros_borrados": borradas.deleted_count,
    })
    return {"message": "Entrega deshecha: vuelve a quedar por entregar"}

@api_router.get("/admin/cycles/{participant_id}")
async def get_participant_cycles(participant_id: str, current_user: dict = Depends(get_current_user)):
    requiere_staff(current_user)
    cycles = await db.delivery_cycles.find({"participante_id": participant_id}).sort("fecha_entrega", -1).to_list(None)
    for c in cycles:
        c["_id"] = str(c["_id"])
    return cycles

@api_router.get("/admin/cycles")
async def get_all_cycles(current_user: dict = Depends(get_current_user), anio: Optional[int] = None):
    requiere_staff(current_user)
    filtro = {"anio": anio_query(anio)} if anio else {}
    cycles = await db.delivery_cycles.find(filtro).sort("fecha_entrega", -1).to_list(None)
    participantes = await mapa_por_id(db.participants, [c.get("participante_id") for c in cycles], {"nombre": 1, "cedula": 1})
    for c in cycles:
        c["_id"] = str(c["_id"])
        part = participantes.get(str(c.get("participante_id")))
        c["participante"] = {"nombre": part.get("nombre"), "cedula": part.get("cedula")} if part else {"nombre": "Eliminado", "cedula": "-"}
    return cycles

def _rango_fechas(desde: Optional[str], hasta: Optional[str]) -> Optional[dict]:
    date_filter = {}
    for valor, op in ((desde, "$gte"), (hasta, "$lt")):
        if not valor:
            continue
        try:
            d = datetime.fromisoformat(valor.replace('Z', '+00:00'))
        except (ValueError, AttributeError):
            continue
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        date_filter[op] = d + timedelta(days=1) if op == "$lt" else d  # "hasta" incluye ese día
    return date_filter or None

async def resumen_ciclo(anio: Optional[int], desde: Optional[str] = None, hasta: Optional[str] = None) -> dict:
    """Totales de un ciclo: recaudado, ganancia, a entregar, ya entregado y lo que falta."""
    cfg = await config_ciclo(anio_query(anio))
    anio = cfg["anio"]
    inscritos = await inscripciones_de(anio)
    participants = await db.participants.find({"archivado": {"$ne": True}}).to_list(None)
    participants = [p for p in participants if str(p["_id"]) in inscritos]
    totales = await totales_por_participante(anio, _rango_fechas(desde, hasta))
    vencidas = semanas_transcurridas(cfg)

    r = Counter()
    for p in participants:
        pid = str(p["_id"])
        res = completar_resumen(dict(p), inscritos[pid], totales.get(pid, 0), cfg)
        r["total_recaudado"] += res["total_pagado"]
        r["ganancia_total"] += res["ganancia_final"]
        r["total_a_entregar"] += res["total_a_recibir"]
        if res["entregado"]:
            r["total_entregado"] += res["total_a_recibir"]
            r["participantes_entregados"] += 1
        else:
            r["pendiente_por_entregar"] += res["total_a_recibir"]
            r["total_esperado"] += res["total_esperado"]
            if res["total_pagado"] > 0:
                r["participantes_por_entregar"] += 1
        if res["estado"] in ("activo", "congelado", "retirado"):
            r[f"participantes_{res['estado']}s" if res["estado"] != "activo" else "participantes_activos"] += 1
        if res["estado"] == "activo" and semanas_atrasado(res["cuota_semanal"], res["total_pagado"], vencidas) >= 1:
            r["participantes_atrasados"] += 1

    return {
        "anio": anio,
        "total_participantes": len(participants),
        "total_recaudado": r["total_recaudado"],
        "total_esperado": r["total_esperado"],
        "ganancia_total": r["ganancia_total"],
        "total_a_entregar": r["total_a_entregar"],
        "total_entregado": r["total_entregado"],
        "pendiente_por_entregar": r["pendiente_por_entregar"],
        "participantes_activos": r["participantes_activos"],
        "participantes_congelados": r["participantes_congelados"],
        "participantes_retirados": r["participantes_retirados"],
        "participantes_entregados": r["participantes_entregados"],
        "participantes_por_entregar": r["participantes_por_entregar"],
        "participantes_atrasados": r["participantes_atrasados"],
        "interes_rate": cfg["interes_rate"],
        "tasa_congelado": cfg.get("tasa_congelado", 0.03),
        "semanas_ciclo": cfg.get("semanas_ciclo", 45),
        "semanas_vencidas": vencidas,
        "semanas_congelar": cfg.get("semanas_congelar", 4),
        "fecha_inicio_ciclo": cfg.get("fecha_inicio_ciclo"),
    }

@api_router.get("/admin/stats")
async def get_stats(
    current_user: dict = Depends(get_current_user),
    anio: Optional[int] = None,
    desde: Optional[str] = None,
    hasta: Optional[str] = None
):
    requiere_staff(current_user)
    return await resumen_ciclo(anio, desde, hasta)

@api_router.get("/participant/{cedula}/pdf")
async def participant_pdf_public(cedula: str):
    """Estado de cuenta público por cédula (mismo modelo de acceso que la vista del participante)."""
    participant = await db.participants.find_one({"cedula": cedula})
    if not participant or participant.get("archivado"):
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    participant, cfg = await resumen_publico(participant)
    buf = participant_statement_pdf(participant, cfg)
    return pdf_response(buf, f"estado_cuenta_{cedula}.pdf")

# ============== SETTINGS ==============
@api_router.get("/admin/settings")
async def get_admin_settings(current_user: dict = Depends(get_current_user), anio: Optional[int] = None):
    """Configuración de un ciclo (por defecto el actual)."""
    requiere_staff(current_user)
    cfg = await config_ciclo(anio_query(anio))
    return {**cfg, "ciclo_actual": await anio_actual()}

@api_router.put("/admin/settings")
async def update_settings(request: UpdateSettingsRequest, current_user: dict = Depends(get_current_user)):
    requiere_admin(current_user, "Solo administradores pueden cambiar configuración")
    if request.interes_rate < 0 or request.interes_rate > 1:
        raise HTTPException(status_code=400, detail="La tasa debe estar entre 0 y 1 (ej: 0.12 = 12%)")
    anio = (await config_ciclo(anio_query(request.anio)))["anio"]

    update = {"interes_rate": request.interes_rate}
    if request.semanas_ciclo is not None:
        if request.semanas_ciclo < 1 or request.semanas_ciclo > 104:
            raise HTTPException(status_code=400, detail="Semanas debe estar entre 1 y 104")
        update["semanas_ciclo"] = request.semanas_ciclo
    if request.fecha_inicio_ciclo is not None:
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
            raise HTTPException(status_code=400, detail="Las semanas para avisar deben estar entre 1 y 52")
        update["semanas_congelar"] = request.semanas_congelar

    await db.ciclos.update_one({"anio": anio}, {"$set": update, "$setOnInsert": {"_id": str(anio)}}, upsert=True)
    await log_audit("update", "settings", str(anio), current_user, {"anio": anio, "new_values": update})
    return {"message": "Configuración actualizada", "anio": anio, **update}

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
    min_semanas: int = 1,
    anio: Optional[int] = None,
):
    """
    Participantes atrasados en un ciclo.

    - semanas vencidas = (hoy - inicio del ciclo) / 7, sin pasar de las semanas del ciclo
    - deuda = cuota de ese año * semanas vencidas - lo pagado en ese año
    - aparece si la deuda es de al menos `min_semanas` cuotas completas
    - severidad: leve (1), moderado (2-3), grave (semanas_congelar o más) -> "para_congelar":
      el sistema solo avisa; congelar es decisión del administrador.

    No aparecen los congelados, los que ya recibieron su entrega ni los archivados.
    """
    requiere_staff(current_user)
    cfg = await config_ciclo(anio_query(anio))
    anio = cfg["anio"]
    fecha_inicio_str = cfg.get("fecha_inicio_ciclo") or _default_cycle_start()
    semanas_congelar = cfg.get("semanas_congelar", 4)
    weeks_elapsed_global = semanas_transcurridas(cfg)

    inscritos = await inscripciones_de(anio)
    participants = await db.participants.find({"archivado": {"$ne": True}}).to_list(None)
    totales = await totales_por_participante(anio)
    atrasados = []

    for p in participants:
        pid = str(p["_id"])
        ins = inscritos.get(pid)
        if not ins or ins.get("entregado") or ins.get("congelado"):
            continue
        cuota = ins.get("cuota_semanal", 0)
        if cuota <= 0 or weeks_elapsed_global == 0:
            continue

        total_pagado = totales.get(pid, 0)
        total_esperado_a_la_fecha = cuota * weeks_elapsed_global
        deuda = total_esperado_a_la_fecha - total_pagado
        if deuda < (cuota * min_semanas):
            continue

        sem_atraso = int(deuda // cuota)
        if sem_atraso >= semanas_congelar:
            severidad = "grave"
        elif sem_atraso >= 2:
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
            "semanas_atrasado": sem_atraso,
            "total_pagado": total_pagado,
            "total_esperado": total_esperado_a_la_fecha,
            "deuda": deuda,
            "severidad": severidad,
            "para_congelar": sem_atraso >= semanas_congelar,
        })

    atrasados.sort(key=lambda x: x["deuda"], reverse=True)
    return {
        "anio": anio,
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

async def _participantes_del_ciclo(anio: Optional[int]):
    """Participantes inscritos (no archivados) de un ciclo con sus totales."""
    cfg = await config_ciclo(anio_query(anio))
    inscritos = await inscripciones_de(cfg["anio"])
    participants = await db.participants.find({"archivado": {"$ne": True}}).to_list(None)
    totales = await totales_por_participante(cfg["anio"])
    salida = []
    for p in participants:
        pid = str(p["_id"])
        if pid not in inscritos:
            continue
        p["_id"] = pid
        salida.append(completar_resumen(p, inscritos[pid], totales.get(pid, 0), cfg))
    salida.sort(key=lambda x: (x.get("nombre") or "").lower())
    return salida, cfg

@api_router.get("/admin/export/participants")
async def export_participants(current_user: dict = Depends(get_current_user), anio: Optional[int] = None):
    requiere_staff(current_user)
    participants, cfg = await _participantes_del_ciclo(anio)
    estados = {"entregado": "entregado", "retirado": "retiró antes", "congelado": "congelado"}
    enriched = [{
        "cedula": p.get("cedula", ""),
        "nombre": p.get("nombre", "") + (f" ({estados[p['estado']]})" if p["estado"] in estados else ""),
        "telefono": p.get("telefono") or "",
        "cuota_semanal": p.get("cuota_semanal", 0),
        "total_pagado": p["total_pagado"],
        "ganancia_final": p["ganancia_final"],
        "total_a_recibir": p["total_a_recibir"],
    } for p in participants]
    buf = participants_pdf(enriched, cfg)
    return pdf_response(buf, f"participantes_{cfg['anio']}.pdf")

@api_router.get("/admin/export/payments")
async def export_payments(current_user: dict = Depends(get_current_user), anio: Optional[int] = None):
    requiere_staff(current_user)
    anio = anio_query(anio) or await anio_actual()
    payments = await db.payments.find({"anio": anio}).sort("fecha", -1).to_list(None)
    participantes = await mapa_por_id(db.participants, [p.get("participante_id") for p in payments], {"_id": 0, "nombre": 1, "cedula": 1})
    encargados = await mapa_por_id(db.users, [p.get("encargado_id") for p in payments], {"_id": 0, "name": 1})
    enriched = []
    for pm in payments:
        enriched.append({
            "fecha": pm.get("fecha"),
            "monto": pm.get("monto", 0),
            "semanas_cubiertas": pm.get("semanas_cubiertas", []),
            "es_abono_parcial": pm.get("es_abono_parcial", False),
            "participante": participantes.get(str(pm.get("participante_id"))) or {"nombre": "Eliminado", "cedula": "-"},
            "encargado": encargados.get(str(pm.get("encargado_id"))) or {"name": "Desconocido"},
        })
    buf = payments_pdf(enriched, anio)
    return pdf_response(buf, f"pagos_{anio}.pdf")

@api_router.get("/admin/export/cycles")
async def export_cycles(current_user: dict = Depends(get_current_user), anio: Optional[int] = None):
    requiere_staff(current_user)
    filtro = {"anio": anio_query(anio)} if anio else {}
    cycles = await db.delivery_cycles.find(filtro).sort("fecha_entrega", -1).to_list(None)
    participantes = await mapa_por_id(db.participants, [c.get("participante_id") for c in cycles], {"_id": 0, "nombre": 1, "cedula": 1})
    enriched = [{
        "fecha_entrega": c.get("fecha_entrega"),
        "anio": c.get("anio"),
        "ciclo_numero": c.get("ciclo_numero", 1),
        "total_pagado": c.get("total_pagado", 0),
        "ganancia": c.get("ganancia", 0),
        "monto_entregado": c.get("monto_entregado", 0),
        "entregado_por": c.get("entregado_por", ""),
        "participante": participantes.get(str(c.get("participante_id"))) or {"nombre": "Eliminado", "cedula": "-"},
    } for c in cycles]
    buf = cycles_pdf(enriched)
    return pdf_response(buf, f"historial_entregas{'_' + str(anio) if anio else ''}.pdf")

@api_router.get("/admin/export/atrasados")
async def export_atrasados(current_user: dict = Depends(get_current_user), anio: Optional[int] = None):
    data = await get_atrasados(current_user, 1, anio)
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
async def export_participant_statement(participant_id: str, current_user: dict = Depends(get_current_user),
                                       anio: Optional[int] = None):
    requiere_staff(current_user)
    participant = await get_participant_detail(participant_id, current_user, anio)
    cfg = await config_ciclo(participant["anio"])
    buf = participant_statement_pdf(participant, cfg)
    return pdf_response(buf, f"estado_cuenta_{participant.get('cedula', participant_id)}_{participant['anio']}.pdf")

@api_router.get("/admin/export/comprobante/{participant_id}")
async def export_comprobante(participant_id: str, current_user: dict = Depends(get_current_user),
                             anio: Optional[int] = None):
    """Comprobante de entrega para firmar (solo si ya se registró la entrega de ese ciclo)."""
    requiere_staff(current_user)
    participant = await get_participant_detail(participant_id, current_user, anio)
    if not participant.get("entregado"):
        raise HTTPException(status_code=400, detail="Todavía no se ha registrado la entrega de este ciclo.")
    cfg = await config_ciclo(participant["anio"])
    buf = comprobante_entrega_pdf(participant, cfg)
    return pdf_response(buf, f"comprobante_entrega_{participant.get('cedula') or participant.get('codigo')}_{participant['anio']}.pdf")

@api_router.get("/admin/export/cierre")
async def export_cierre(current_user: dict = Depends(get_current_user), anio: Optional[int] = None):
    """Resumen de la liquidación del año: quién recibió, cuánto, cuándo y quién falta."""
    requiere_staff(current_user)
    participants, cfg = await _participantes_del_ciclo(anio)
    orden = {"activo": 0, "congelado": 1, "entregado": 2, "retirado": 3}
    participants.sort(key=lambda p: (orden.get(p["estado"], 9), (p.get("nombre") or "").lower()))
    resumen = await resumen_ciclo(cfg["anio"])
    buf = cierre_ciclo_pdf({"anio": cfg["anio"], "resumen": resumen, "participantes": participants})
    return pdf_response(buf, f"cierre_ciclo_{cfg['anio']}.pdf")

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

async def migrar_a_ciclos():
    """Pasa los datos al modelo de ciclos por año. Se puede correr varias veces sin duplicar nada.

    1. Crea el ciclo actual (con los ajustes que había) y lo marca como actual.
    2. Inscribe a cada participante en ese ciclo con su cuota y su estado (congelado).
    3. Pone el año a los pagos que no lo tienen.
    4. Las entregas hechas con la versión anterior BORRABAN los pagos: se recuperan desde la
       copia guardada en la entrega, se ponen en su año y la persona queda como "entregada".
    """
    settings = await db.settings.find_one({"_id": "global"}) or {}
    inicio = settings.get("fecha_inicio_ciclo") or _default_cycle_start()
    anio0 = settings.get("ciclo_actual") or int(inicio[:4])
    resumen = Counter()

    if not await db.ciclos.find_one({"anio": anio0}):
        await db.ciclos.insert_one({
            "_id": str(anio0), "anio": anio0,
            "semanas_ciclo": settings.get("semanas_ciclo") or 52,
            "fecha_inicio_ciclo": inicio,
            "interes_rate": settings.get("interes_rate", 0.12),
            "tasa_congelado": settings.get("tasa_congelado") or 0.03,
            "semanas_congelar": settings.get("semanas_congelar") or 4,
            "creado": datetime.now(timezone.utc), "creado_por": "migración",
        })
        resumen["ciclo_creado"] = anio0
    if settings.get("ciclo_actual") != anio0:
        await db.settings.update_one({"_id": "global"}, {"$set": {"ciclo_actual": anio0}}, upsert=True)

    # 2. Inscripciones del ciclo actual (solo para quien todavía no tiene ninguna)
    con_inscripcion = set(await db.inscripciones.distinct("participante_id"))
    async for p in db.participants.find():
        pid = str(p["_id"])
        if pid in con_inscripcion:
            continue
        await db.inscripciones.insert_one({
            "participante_id": pid, "anio": anio0, "cuota_semanal": p.get("cuota_semanal", 0),
            "congelado": bool(p.get("congelado")), "fecha_congelado": p.get("fecha_congelado"),
            "entregado": False, "creado": datetime.now(timezone.utc),
        })
        resumen["inscripciones"] += 1

    # 3. Año en los pagos
    res = await db.payments.update_many({"anio": {"$exists": False}}, {"$set": {"anio": anio0}})
    resumen["pagos_con_anio"] = res.modified_count

    # 4. Entregas de la versión anterior (sin año): recuperar pagos y marcar entregado
    inicio_dt = datetime.strptime(inicio, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    usuarios = {u.get("email"): str(u["_id"]) async for u in db.users.find({}, {"email": 1})}
    async for c in db.delivery_cycles.find({"anio": {"$exists": False}}).sort("fecha_entrega", 1):
        pid = c["participante_id"]
        fecha = c.get("fecha_entrega") or datetime.now(timezone.utc)
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=timezone.utc)
        anio = anio0 if fecha >= inicio_dt else min(fecha.year, anio0 - 1)
        if anio != anio0 and not await db.ciclos.find_one({"anio": anio}):
            await db.ciclos.insert_one({
                "_id": str(anio), "anio": anio, "semanas_ciclo": settings.get("semanas_ciclo") or 52,
                "fecha_inicio_ciclo": f"{anio}-01-01", "interes_rate": c.get("interes_rate_usado") or 0.12,
                "tasa_congelado": 0.03, "semanas_congelar": 4,
                "creado": datetime.now(timezone.utc), "creado_por": "migración",
            })

        cid = str(c["_id"])
        if not await db.payments.count_documents({"restaurado_de_entrega": cid}, limit=1):
            nuevos = []
            for s in c.get("payments_snapshot", []):
                enc = s.get("encargado") or {}
                nuevos.append({
                    "participante_id": pid, "anio": anio, "monto": s.get("monto", 0), "fecha": s.get("fecha"),
                    "semanas_cubiertas": s.get("semanas_cubiertas", []), "es_abono_parcial": s.get("es_abono_parcial", False),
                    "encargado_id": usuarios.get(enc.get("email"), "desconocido"), "nota": s.get("nota"),
                    "medio": s.get("medio", "efectivo"), "restaurado_de_entrega": cid,
                })
            if nuevos:
                await db.payments.insert_many(nuevos)
                resumen["pagos_recuperados"] += len(nuevos)

        await db.inscripciones.update_one(
            {"participante_id": pid, "anio": anio},
            {"$set": {
                "cuota_semanal": c.get("cuota_semanal_ciclo", 0),
                "congelado": bool(c.get("estaba_congelado")),
                "entregado": True,
                "tipo_entrega": c.get("tipo_entrega", "final"),
                "fecha_entrega": fecha,
                "monto_entregado": c.get("monto_entregado", 0),
                "ganancia_entregada": c.get("ganancia", 0),
                "tasa_entregada": c.get("interes_rate_usado", 0),
                "entregado_por": c.get("entregado_por", ""),
                "entrega_id": cid,
            }, "$setOnInsert": {"creado": datetime.now(timezone.utc)}},
            upsert=True,
        )
        await db.delivery_cycles.update_one({"_id": c["_id"]}, {"$set": {"anio": anio}})
        resumen["entregas_migradas"] += 1

    # Campos que ahora viven en la inscripción de cada año
    res = await db.participants.update_many(
        {"$or": [{"retirado": {"$exists": True}}, {"congelado": {"$exists": True}}, {"entregado": {"$exists": True}},
                 {"ciclo_actual": {"$exists": True}}, {"activo": {"$exists": True}}]},
        {"$unset": {"retirado": "", "fecha_retiro": "", "congelado": "", "fecha_congelado": "", "entregado": "",
                    "ciclo_actual": "", "activo": ""}},
    )
    resumen["participantes_limpiados"] = res.modified_count

    if any(v for v in resumen.values()):
        logger.info(f"Migración a ciclos por año: {dict(resumen)}")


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

    await db.inscripciones.create_index([("participante_id", 1), ("anio", 1)], unique=True)
    await db.inscripciones.create_index("anio")
    await db.payments.create_index([("anio", 1), ("participante_id", 1)])
    await db.delivery_cycles.create_index("participante_id")
    await migrar_a_ciclos()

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

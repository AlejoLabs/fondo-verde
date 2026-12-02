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
from typing import Optional, List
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
            "semanas_ciclo": 52,
            "fecha_inicio_ciclo": _default_cycle_start(),
        }
        await db.settings.insert_one(settings)
    elif not settings.get("fecha_inicio_ciclo"):
        # Backfill legacy settings docs
        fecha = _default_cycle_start()
        await db.settings.update_one({"_id": "global"}, {"$set": {"fecha_inicio_ciclo": fecha}})
        settings["fecha_inicio_ciclo"] = fecha
    return settings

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

class CreatePaymentRequest(BaseModel):
    participante_id: str
    monto: float = Field(..., gt=0, description="El monto debe ser mayor a 0")
    fecha: Optional[str] = None
    nota: Optional[str] = None
    encargado_id: Optional[str] = None

class UpdatePaymentRequest(BaseModel):
    monto: Optional[float] = Field(None, gt=0, description="El monto debe ser mayor a 0")
    fecha: Optional[str] = None
    nota: Optional[str] = None

class MarkDeliveredRequest(BaseModel):
    participante_id: str
    monto_entregado: float = Field(..., gt=0, description="El monto debe ser mayor a 0")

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
    if not participant:
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    
    participant_id = str(participant["_id"])
    participant["_id"] = participant_id
    
    payments = await db.payments.find({"participante_id": participant_id}).sort("fecha", 1).to_list(None)
    for payment in payments:
        payment["_id"] = str(payment["_id"])
    
    settings = await get_settings()
    rate = settings["interes_rate"]
    semanas = settings.get("semanas_ciclo", 52)
    
    participant["payments"] = payments
    participant["total_pagado"] = sum(p.get("monto", 0) for p in payments)
    participant["total_esperado"] = participant["cuota_semanal"] * semanas
    participant["interes_rate"] = rate
    participant["ganancia_final"] = participant["total_pagado"] * rate
    participant["total_a_recibir"] = participant["total_pagado"] + participant["ganancia_final"]
    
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
async def get_participants(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    participants = await db.participants.find({}, {"_id": 1, "codigo": 1, "cedula": 1, "nombre": 1, "cuota_semanal": 1, "telefono": 1, "fecha_inicio": 1, "activo": 1, "entregado": 1}).to_list(None)
    
    settings = await get_settings()
    rate = settings["interes_rate"]
    semanas = settings.get("semanas_ciclo", 52)
    
    for participant in participants:
        participant["_id"] = str(participant["_id"])
        payments = await db.payments.find({"participante_id": participant["_id"]}).to_list(None)
        participant["total_pagado"] = sum(p.get("monto", 0) for p in payments)
        participant["total_esperado"] = participant["cuota_semanal"] * semanas
        participant["ganancia_final"] = participant["total_pagado"] * rate
        participant["total_a_recibir"] = participant["total_pagado"] + participant["ganancia_final"]
    
    return participants

@api_router.get("/admin/participants/{participant_id}")
async def get_participant_detail(participant_id: str, current_user: dict = Depends(get_current_user)):
    participant = await db.participants.find_one({"_id": ObjectId(participant_id)})
    if not participant:
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    
    participant["_id"] = str(participant["_id"])
    payments = await db.payments.find({"participante_id": participant_id}).to_list(None)
    
    for payment in payments:
        payment["_id"] = str(payment["_id"])
        encargado = await db.users.find_one({"_id": ObjectId(payment["encargado_id"])}, {"_id": 0, "name": 1, "email": 1})
        payment["encargado"] = encargado if encargado else {"name": "Desconocido"}
    
    settings = await get_settings()
    rate = settings["interes_rate"]
    semanas = settings.get("semanas_ciclo", 52)
    
    participant["payments"] = payments
    participant["total_pagado"] = sum(p.get("monto", 0) for p in payments)
    participant["total_esperado"] = participant["cuota_semanal"] * semanas
    participant["interes_rate"] = rate
    participant["ganancia_final"] = participant["total_pagado"] * rate
    participant["total_a_recibir"] = participant["total_pagado"] + participant["ganancia_final"]
    
    # Include cycle history
    cycles = await db.delivery_cycles.find({"participante_id": participant_id}).sort("ciclo_numero", -1).to_list(None)
    for c in cycles:
        c["_id"] = str(c["_id"])
    participant["cycles"] = cycles
    
    return participant

@api_router.put("/admin/participants/{participant_id}")
async def update_participant(participant_id: str, request: UpdateParticipantRequest, current_user: dict = Depends(get_current_user)):
    update_data = {k: v for k, v in request.model_dump().items() if v is not None}
    if not update_data:
        raise HTTPException(status_code=400, detail="No hay datos para actualizar")
    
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

@api_router.delete("/admin/participants/{participant_id}")
async def delete_participant(participant_id: str, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Solo administradores pueden eliminar participantes")
    
    participant = await db.participants.find_one({"_id": ObjectId(participant_id)})
    result = await db.participants.delete_one({"_id": ObjectId(participant_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    
    payments_count = await db.payments.count_documents({"participante_id": participant_id})
    await db.payments.delete_many({"participante_id": participant_id})
    await log_audit("delete", "participant", participant_id, current_user, {
        "nombre": participant.get("nombre", "") if participant else "",
        "cedula": participant.get("cedula", "") if participant else "",
        "pagos_eliminados": payments_count
    })
    return {"message": "Participante eliminado"}

@api_router.post("/admin/payments")
async def create_payment(request: CreatePaymentRequest, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    participant = await db.participants.find_one({"_id": ObjectId(request.participante_id)})
    if not participant:
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    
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
        "nota": request.nota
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
    payments = await db.payments.find({}).to_list(None)
    
    for payment in payments:
        payment["_id"] = str(payment["_id"])
        participant = await db.participants.find_one({"_id": ObjectId(payment["participante_id"])}, {"_id": 0, "nombre": 1, "cedula": 1})
        payment["participante"] = participant if participant else {"nombre": "Desconocido"}
        encargado = await db.users.find_one({"_id": ObjectId(payment["encargado_id"])}, {"_id": 0, "name": 1})
        payment["encargado"] = encargado if encargado else {"name": "Desconocido"}
    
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
    
    if not update_data:
        raise HTTPException(status_code=400, detail="No hay datos para actualizar")
    
    await db.payments.update_one({"_id": ObjectId(payment_id)}, {"$set": update_data})
    
    # Recalculate semanas_cubiertas for all payments of this participant if monto changed
    if request.monto is not None:
        participant = await db.participants.find_one({"_id": ObjectId(payment["participante_id"])})
        cuota = participant.get("cuota_semanal", 0) if participant else 0
        all_payments = await db.payments.find({"participante_id": payment["participante_id"]}).sort("fecha", 1).to_list(None)
        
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
    
    # Recalculate semanas_cubiertas for remaining payments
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
    
    await log_audit("delete", "payment", payment_id, current_user, {
        "monto": payment.get("monto", 0),
        "participante_id": participante_id
    })
    return {"message": "Pago eliminado"}

@api_router.post("/admin/mark-delivered")
async def mark_delivered(request: MarkDeliveredRequest, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Solo administradores pueden marcar entrega")
    
    participant = await db.participants.find_one({"_id": ObjectId(request.participante_id)})
    if not participant:
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    
    # Get all current payments
    payments = await db.payments.find({"participante_id": request.participante_id}).sort("fecha", 1).to_list(None)
    
    # Snapshot of payments for the cycle history
    payments_snapshot = []
    for p in payments:
        encargado = await db.users.find_one({"_id": ObjectId(p["encargado_id"])}, {"_id": 0, "name": 1, "email": 1}) if p.get("encargado_id") else None
        payments_snapshot.append({
            "monto": p.get("monto", 0),
            "fecha": p.get("fecha"),
            "semanas_cubiertas": p.get("semanas_cubiertas", []),
            "es_abono_parcial": p.get("es_abono_parcial", False),
            "encargado": encargado if encargado else {"name": "Desconocido"},
            "nota": p.get("nota")
        })
    
    total_pagado = sum(p.get("monto", 0) for p in payments)
    settings = await get_settings()
    rate = settings["interes_rate"]
    ganancia = total_pagado * rate
    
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
        "monto_entregado": request.monto_entregado,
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
    
    # Reset participant for new cycle
    await db.participants.update_one(
        {"_id": ObjectId(request.participante_id)},
        {"$set": {
            "entregado": False,
            "fecha_inicio": datetime.now(timezone.utc),
            "ciclo_actual": cycle_number + 1
        }}
    )
    
    await log_audit("deliver", "cycle", str(cycle_doc.get("_id", "")), current_user, {
        "participante_id": request.participante_id,
        "participante_nombre": participant.get("nombre", ""),
        "ciclo_numero": cycle_number,
        "monto_entregado": request.monto_entregado,
        "total_pagado": total_pagado,
        "ganancia": ganancia
    })
    
    return {"message": "Entrega registrada y nuevo ciclo iniciado", "ciclo_numero": cycle_number}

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
    for c in cycles:
        c["_id"] = str(c["_id"])
        participant = await db.participants.find_one({"_id": ObjectId(c["participante_id"])}, {"_id": 0, "nombre": 1, "cedula": 1})
        c["participante"] = participant if participant else {"nombre": "Eliminado", "cedula": "-"}
    return cycles

@api_router.get("/admin/stats")
async def get_stats(
    current_user: dict = Depends(get_current_user),
    desde: Optional[str] = None,
    hasta: Optional[str] = None
):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    participants = await db.participants.find({}).to_list(None)
    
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
    
    all_payments = await db.payments.find(payment_filter).to_list(None)
    
    settings = await get_settings()
    rate = settings["interes_rate"]
    semanas = settings.get("semanas_ciclo", 52)
    
    total_recaudado = sum(p.get("monto", 0) for p in all_payments)
    total_esperado = sum(p.get("cuota_semanal", 0) * semanas for p in participants)
    ganancia_total = total_recaudado * rate
    total_a_entregar = total_recaudado + ganancia_total
    
    return {
        "total_participantes": len(participants),
        "total_recaudado": total_recaudado,
        "total_esperado": total_esperado,
        "ganancia_total": ganancia_total,
        "total_a_entregar": total_a_entregar,
        "participantes_activos": len([p for p in participants if not p.get("entregado", False)]),
        "interes_rate": rate,
        "semanas_ciclo": semanas
    }

@api_router.get("/participant/{cedula}/pdf")
async def participant_pdf_public(cedula: str):
    """Public PDF download by cedula (same auth model as participant view)."""
    participant = await db.participants.find_one({"cedula": cedula})
    if not participant:
        raise HTTPException(status_code=404, detail="Participante no encontrado")
    
    participant_id = str(participant["_id"])
    participant["_id"] = participant_id
    
    payments = await db.payments.find({"participante_id": participant_id}).sort("fecha", 1).to_list(None)
    for payment in payments:
        payment["_id"] = str(payment["_id"])
        # Add encargado info
        if payment.get("encargado_id"):
            encargado = await db.users.find_one({"_id": ObjectId(payment["encargado_id"])}, {"_id": 0, "name": 1})
            payment["encargado"] = encargado if encargado else {"name": "Desconocido"}
        else:
            payment["encargado"] = {"name": "-"}
    
    settings = await get_settings()
    rate = settings["interes_rate"]
    semanas = settings.get("semanas_ciclo", 52)
    
    participant["payments"] = payments
    participant["total_pagado"] = sum(p.get("monto", 0) for p in payments)
    participant["total_esperado"] = participant["cuota_semanal"] * semanas
    participant["ganancia_final"] = participant["total_pagado"] * rate
    participant["total_a_recibir"] = participant["total_pagado"] + participant["ganancia_final"]
    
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
    - grave: 4+ weeks behind
    """
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")

    settings = await get_settings()
    semanas_total = settings.get("semanas_ciclo", 52)
    fecha_inicio_str = settings.get("fecha_inicio_ciclo") or _default_cycle_start()

    try:
        cycle_start = datetime.strptime(fecha_inicio_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        cycle_start = datetime.strptime(_default_cycle_start(), "%Y-%m-%d").replace(tzinfo=timezone.utc)

    now_utc = datetime.now(timezone.utc)
    days_elapsed_global = (now_utc - cycle_start).days
    weeks_elapsed_global = max(days_elapsed_global // 7, 0)
    # Cap at total cycle length: once the cycle is over, no more "atrasados"
    weeks_elapsed_global = min(weeks_elapsed_global, semanas_total)

    participants = await db.participants.find({}).to_list(None)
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

        payments = await db.payments.find({"participante_id": pid}).to_list(None)
        total_pagado = sum(pm.get("monto", 0) for pm in payments)
        total_esperado_a_la_fecha = cuota * weeks_elapsed_global
        deuda = total_esperado_a_la_fecha - total_pagado

        # Tolerance: only consider atrasado when missing at least min_semanas full weeks
        if deuda < (cuota * min_semanas):
            continue

        semanas_atrasado = int(deuda // cuota)

        if semanas_atrasado >= 4:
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
            "severidad": severidad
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
    rate = settings["interes_rate"]
    semanas = settings.get("semanas_ciclo", 52)
    
    participants = await db.participants.find({}).to_list(None)
    enriched = []
    for p in participants:
        pid = str(p["_id"])
        payments = await db.payments.find({"participante_id": pid}).to_list(None)
        total_pagado = sum(pm.get("monto", 0) for pm in payments)
        enriched.append({
            "cedula": p.get("cedula", ""),
            "nombre": p.get("nombre", ""),
            "telefono": p.get("telefono") or "",
            "cuota_semanal": p.get("cuota_semanal", 0),
            "total_pagado": total_pagado,
            "ganancia_final": total_pagado * rate,
            "total_a_recibir": total_pagado * (1 + rate),
        })
    
    buf = participants_pdf(enriched, settings)
    return pdf_response(buf, "participantes.pdf")

@api_router.get("/admin/export/payments")
async def export_payments(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "staff"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    
    payments = await db.payments.find({}).sort("fecha", -1).to_list(None)
    enriched = []
    for pm in payments:
        participant = await db.participants.find_one({"_id": ObjectId(pm["participante_id"])}, {"_id": 0, "nombre": 1, "cedula": 1}) if pm.get("participante_id") else None
        encargado = await db.users.find_one({"_id": ObjectId(pm["encargado_id"])}, {"_id": 0, "name": 1}) if pm.get("encargado_id") else None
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
    enriched = []
    for c in cycles:
        participant = await db.participants.find_one({"_id": ObjectId(c["participante_id"])}, {"_id": 0, "nombre": 1, "cedula": 1}) if c.get("participante_id") else None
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
    
    for pm in payments:
        total_mes += pm.get("monto", 0)
        participant = await db.participants.find_one({"_id": ObjectId(pm["participante_id"])}, {"_id": 0, "nombre": 1, "cedula": 1}) if pm.get("participante_id") else None
        encargado = await db.users.find_one({"_id": ObjectId(pm["encargado_id"])}, {"_id": 0, "name": 1}) if pm.get("encargado_id") else None
        enc_name = encargado["name"] if encargado else "Desconocido"
        encargados_count[enc_name] = encargados_count.get(enc_name, 0) + pm.get("monto", 0)
        if pm.get("participante_id"):
            participantes_unicos.add(pm["participante_id"])
        pagos_detalle.append({
            "fecha": pm.get("fecha").isoformat() if pm.get("fecha") else "",
            "participante": participant["nombre"] if participant else "Eliminado",
            "cedula": participant.get("cedula", "-") if participant else "-",
            "monto": pm.get("monto", 0),
            "encargado": enc_name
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

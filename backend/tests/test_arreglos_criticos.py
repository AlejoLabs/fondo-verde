"""Pruebas de los arreglos críticos contra un servidor real y una MongoDB de pruebas.

Se ejecuta por fases desde .github/workflows/pruebas-backend.yml:

  python tests/test_arreglos_criticos.py preparar   (antes de arrancar el servidor)
  python tests/test_arreglos_criticos.py fase1      (servidor con ADMIN_PASSWORD inicial)
  python tests/test_arreglos_criticos.py fase2      (tras reiniciar: la contraseña NO se pisa)
  python tests/test_arreglos_criticos.py fase3      (sin JWT_SECRET y con admin123 de ejemplo)

NUNCA correr contra la base de datos real: inserta y borra datos.
"""
import os
import sys
from datetime import datetime, timezone

import requests
from pymongo import MongoClient

API = os.environ.get("API_URL", "http://127.0.0.1:8000") + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]

ADMIN = os.environ.get("ADMIN_EMAIL", "admin@prueba.com")
CLAVE_INICIAL = "ClaveInicial123"
CLAVE_NUEVA = "ClaveNueva456"


def ok(cond, msg):
    if not cond:
        print(f"FALLA: {msg}")
        sys.exit(1)
    print(f"ok   {msg}")


def login(email, password):
    return requests.post(f"{API}/auth/admin/login", json={"email": email, "password": password}, timeout=30)


def preparar():
    assert "prueba" in os.environ["DB_NAME"], "solo se corre contra una base de pruebas"
    db.client.drop_database(os.environ["DB_NAME"])
    db.payments.insert_one({
        "participante_id": "legado", "monto": 1,
        "fecha": datetime(2026, 3, 1, 0, 0, tzinfo=timezone.utc),
        "semanas_cubiertas": [], "es_abono_parcial": True, "encargado_id": "legado",
    })
    print("ok   base de pruebas lista con un pago antiguo a medianoche UTC")


def fase1():
    legado = db.payments.find_one({"participante_id": "legado"})
    ok(legado["fecha"].hour == 12 and legado["fecha"].day == 1,
       "pago antiguo a medianoche pasó a 12:00 UTC del mismo día")
    db.payments.delete_one({"_id": legado["_id"]})

    r = login(ADMIN, CLAVE_INICIAL)
    ok(r.status_code == 200, "admin creado con ADMIN_PASSWORD y puede entrar")
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    r = requests.post(f"{API}/auth/change-password", headers=h,
                      json={"current_password": CLAVE_INICIAL, "new_password": CLAVE_NUEVA}, timeout=30)
    ok(r.status_code == 200, "admin cambia su contraseña desde la página")

    r = requests.post(f"{API}/admin/participants", headers=h,
                      json={"nombre": "Prueba", "cedula": "123", "cuota_semanal": 1000}, timeout=30)
    ok(r.status_code == 200, "crear participante")
    pid = r.json()["_id"]

    r = requests.post(f"{API}/admin/payments", headers=h,
                      json={"participante_id": pid, "monto": 1000, "fecha": "2026-12-02"}, timeout=30)
    ok(r.status_code == 200, "registrar pago con fecha")
    ok(r.json()["fecha"].startswith("2026-12-02T12:00"), f"fecha guardada a mediodía UTC ({r.json()['fecha']})")

    r = requests.post(f"{API}/admin/payments", headers=h,
                      json={"participante_id": pid, "monto": 1000, "fecha": "no-es-fecha"}, timeout=30)
    ok(r.status_code == 400, "fecha inválida se rechaza (antes se ignoraba)")

    r = requests.post(f"{API}/admin/payments", headers=h,
                      json={"participante_id": pid, "monto": -5000}, timeout=30)
    ok(r.status_code == 422, "monto negativo se rechaza")

    # Más de 1.000 pagos: los totales deben sumarlos todos
    extra = 1500
    db.payments.insert_many([{
        "participante_id": pid, "monto": 1000, "semanas_cubiertas": [], "es_abono_parcial": False,
        "encargado_id": "x", "fecha": datetime(2026, 6, 1, 12, tzinfo=timezone.utc),
    } for _ in range(extra)])
    esperado = 1000 * (extra + 1)

    r = requests.get(f"{API}/admin/stats", headers=h, timeout=60)
    ok(r.json()["total_recaudado"] == esperado,
       f"total recaudado con {extra + 1} pagos = {r.json()['total_recaudado']} (esperado {esperado})")

    r = requests.get(f"{API}/admin/participants", headers=h, timeout=60)
    ok(r.json()[0]["total_pagado"] == esperado, "total pagado del participante incluye todos los pagos")


def fase2():
    ok(login(ADMIN, CLAVE_INICIAL).status_code == 401, "tras reiniciar, la contraseña vieja ya no sirve")
    ok(login(ADMIN, CLAVE_NUEVA).status_code == 200, "tras reiniciar, se conserva la contraseña cambiada")


def fase3():
    ok(login(ADMIN, CLAVE_NUEVA).status_code == 200, "sin JWT_SECRET el servidor arranca y se puede entrar")
    ok(db.users.find_one({"email": "otro@prueba.com"}) is None,
       "con ADMIN_PASSWORD=admin123 no se crea un admin con contraseña conocida")
    forjado = __import__("jwt").encode(
        {"sub": str(db.users.find_one({"email": ADMIN})["_id"]), "type": "access",
         "exp": datetime(2100, 1, 1, tzinfo=timezone.utc)},
        "default-secret-key-change-in-production", algorithm="HS256")
    r = requests.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {forjado}"}, timeout=30)
    ok(r.status_code == 401, "un token firmado con la clave por defecto antigua es rechazado")


if __name__ == "__main__":
    {"preparar": preparar, "fase1": fase1, "fase2": fase2, "fase3": fase3}[sys.argv[1]]()

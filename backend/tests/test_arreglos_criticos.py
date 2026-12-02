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
from datetime import datetime, timedelta, timezone

import requests
from bson import ObjectId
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

    reglas_2027(h)


def reglas_2027(h):
    """Reglamento 2027: congelado, retiro anticipado, cuota fija, medio de pago, archivar."""
    def post(ruta, **kw):
        return requests.post(f"{API}{ruta}", headers=h, timeout=30, **kw)

    def get(ruta, **kw):
        return requests.get(f"{API}{ruta}", headers=h, timeout=60, **kw)

    def nuevo(nombre, cedula, cuota=10000):
        r = post("/admin/participants", json={"nombre": nombre, "cedula": cedula, "cuota_semanal": cuota})
        ok(r.status_code == 200, f"crear participante {nombre}")
        return r.json()["_id"]

    def pagar(pid, monto=10000, **extra):
        return post("/admin/payments", json={"participante_id": pid, "monto": monto, "fecha": "2026-11-01", **extra})

    # Ajustes: valores por defecto y validación de los campos nuevos
    ajustes = get("/admin/settings").json()
    ok(ajustes.get("tasa_congelado") == 0.03 and ajustes.get("semanas_congelar") == 4,
       f"ajustes traen 3% para congelados y 4 semanas para congelar "
       f"({ajustes.get('tasa_congelado')}, {ajustes.get('semanas_congelar')})")
    ok(requests.put(f"{API}/admin/settings", headers=h, timeout=30,
                    json={"interes_rate": 0.12, "tasa_congelado": 2}).status_code == 400,
       "tasa de congelados fuera de rango se rechaza")
    inicio = (datetime.now(timezone.utc) - timedelta(weeks=10, days=1)).strftime("%Y-%m-%d")
    r = requests.put(f"{API}/admin/settings", headers=h, timeout=30,
                     json={"interes_rate": 0.12, "semanas_ciclo": 45, "fecha_inicio_ciclo": inicio})
    ok(r.status_code == 200, "ciclo de 45 semanas que empezó hace 10 semanas")

    # Medio de pago
    ana = nuevo("Ana", "2001")
    r = pagar(ana, medio="transferencia")
    ok(r.status_code == 200 and db.payments.find_one({"participante_id": ana})["medio"] == "transferencia",
       "pago por transferencia queda guardado")
    pagar(ana)
    ok(db.payments.find_one({"participante_id": ana, "medio": "efectivo"}) is not None,
       "pago sin medio queda como efectivo")
    ok(pagar(ana, medio="bitcoin").status_code == 422, "medio de pago desconocido se rechaza")

    # Cuota fija una vez hay pagos
    r = requests.put(f"{API}/admin/participants/{ana}", headers=h, timeout=30,
                     json={"nombre": "Ana", "cuota_semanal": 20000})
    ok(r.status_code == 400, "no se puede cambiar la cuota con pagos registrados")
    r = requests.put(f"{API}/admin/participants/{ana}", headers=h, timeout=30,
                     json={"nombre": "Ana María", "cuota_semanal": 10000})
    ok(r.status_code == 200, "editar el nombre con la misma cuota sí se puede")
    beto = nuevo("Beto", "2002")
    r = requests.put(f"{API}/admin/participants/{beto}", headers=h, timeout=30,
                     json={"nombre": "Beto", "cuota_semanal": 15000})
    ok(r.status_code == 200, "sin pagos todavía se puede cambiar la cuota")

    # Atrasados: Beto no ha pagado nada en 10 semanas -> para congelar
    at = get("/admin/atrasados").json()
    fila = next((a for a in at["atrasados"] if a["_id"] == beto), None)
    ok(fila is not None and fila["para_congelar"] and fila["severidad"] == "grave",
       f"Beto (10 semanas sin pagar) sale como 'para congelar' ({fila and fila['semanas_atrasado']} sem)")
    lista = {p["_id"]: p for p in get("/admin/participants").json()}
    ok(lista[beto]["semanas_atrasado"] == 10, f"la lista muestra las semanas de atraso ({lista[beto]['semanas_atrasado']})")
    ok(lista[beto]["semanas_vencidas"] == 10, "la lista trae las semanas vencidas del ciclo (para la deuda al pagar)")
    ok(pagar(beto).status_code == 200, "muy atrasado pero sin congelar: puede seguir pagando (congelar no es automático)")

    # Congelar: no recibe pagos y gana 3%
    carla = nuevo("Carla", "2003")
    pagar(carla, 40000)
    ok(post(f"/admin/participants/{carla}/congelar", json={"motivo": "4 semanas sin pagar"}).status_code == 200,
       "congelar participante")
    r = pagar(carla)
    ok(r.status_code == 400 and "congelado" in r.json()["detail"], "congelado no puede pagar más")
    det = get(f"/admin/participants/{carla}").json()
    ok(det["estado"] == "congelado" and det["interes_rate"] == 0.03 and round(det["ganancia_final"]) == 1200,
       f"congelado gana 3% (ganancia {det.get('ganancia_final')})")
    ok(all(a["_id"] != carla for a in get("/admin/atrasados").json()["atrasados"]),
       "congelado ya no aparece en atrasados")
    pdf = requests.get(f"{API}/participant/2003/pdf", timeout=60)
    ok(pdf.status_code == 200 and pdf.content[:4] == b"%PDF", "estado de cuenta PDF de un congelado se genera")
    ok(post(f"/admin/participants/{carla}/descongelar").status_code == 200 and pagar(carla).status_code == 200,
       "al descongelar vuelve a poder pagar")
    post(f"/admin/participants/{carla}/congelar")
    r = post("/admin/mark-delivered", json={"participante_id": carla})
    ok(r.status_code == 200 and r.json()["tasa"] == 0.03 and round(r.json()["monto_entregado"]) == 51500,
       f"entrega final de un congelado paga 3% ({r.json().get('monto_entregado')})")
    ok(get(f"/admin/participants/{carla}").json()["estado"] == "activo",
       "tras la entrega final queda activo para el nuevo ciclo")

    # Retiro anticipado: sin intereses, queda retirado y no paga más
    r = post("/admin/mark-delivered", json={"participante_id": ana, "tipo": "anticipado"})
    ok(r.status_code == 200 and r.json()["tasa"] == 0 and r.json()["monto_entregado"] == 20000,
       f"retiro anticipado entrega solo lo ahorrado ({r.json().get('monto_entregado')})")
    ok(pagar(ana).status_code == 400, "quien se retiró no puede pagar más en el ciclo")
    ok(post("/admin/mark-delivered", json={"participante_id": ana}).status_code == 400,
       "no se puede entregar dos veces a quien ya se retiró")
    ciclo = db.delivery_cycles.find_one({"participante_id": ana})
    ok(ciclo["tipo_entrega"] == "anticipado" and ciclo["payments_snapshot"][0]["medio"] == "transferencia",
       "el historial guarda el tipo de entrega y el medio de cada pago")
    ok(post(f"/admin/participants/{ana}/reactivar").status_code == 200 and pagar(ana).status_code == 200,
       "al reactivarla puede volver a pagar")

    # Estadísticas por estado
    post(f"/admin/participants/{carla}/congelar")
    ok(get("/admin/stats").json()["participantes_congelados"] == 1, "estadísticas cuentan los congelados")

    # Archivar en vez de borrar
    antes = get("/admin/stats").json()
    r = requests.delete(f"{API}/admin/participants/{beto}", headers=h, timeout=30)
    ok(r.status_code == 200 and db.participants.find_one({"_id": ObjectId(beto)}) is not None,
       "borrar ahora archiva: el participante sigue en la base")
    ok(db.payments.count_documents({"participante_id": beto}) == 1, "los pagos del archivado se conservan")
    despues = get("/admin/stats").json()
    ok(despues["total_participantes"] == antes["total_participantes"] - 1
       and despues["total_recaudado"] == antes["total_recaudado"] - 10000,
       "el archivado no cuenta en las estadísticas")
    ok(all(p["_id"] != beto for p in get("/admin/participants").json()), "el archivado no sale en la lista")
    ok(any(p["_id"] == beto for p in get("/admin/participants", params={"incluir_archivados": "true"}).json()),
       "con 'ver archivados' sí sale")
    ok(pagar(beto).status_code == 400, "al archivado no se le registran pagos")
    ok(requests.post(f"{API}/auth/participant/login", json={"cedula": "2002"}, timeout=30).status_code == 404,
       "el archivado no puede consultar")
    ok(post(f"/admin/participants/{beto}/restaurar").status_code == 200
       and any(p["_id"] == beto for p in get("/admin/participants").json()),
       "restaurar lo devuelve a la lista con sus pagos")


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

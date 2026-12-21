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
    viejo = db.participants.insert_one({
        "codigo": "P0900", "nombre": "Legado Entregado", "cedula": "9001", "cuota_semanal": 100000,
        "congelado": False, "retirado": False, "entregado": False, "ciclo_actual": 2, "activo": True,
        "fecha_inicio": datetime.now(timezone.utc),
    }).inserted_id
    db.delivery_cycles.insert_one({
        "participante_id": str(viejo), "ciclo_numero": 1, "total_pagado": 4500000, "ganancia": 540000,
        "interes_rate_usado": 0.12, "monto_entregado": 5040000, "tipo_entrega": "final", "estaba_congelado": False,
        "fecha_entrega": datetime.now(timezone.utc), "cuota_semanal_ciclo": 100000, "entregado_por": "Administrador",
        "num_pagos": 1, "payments_snapshot": [{
            "monto": 4500000, "fecha": datetime(2026, 11, 20, 12, tzinfo=timezone.utc), "semanas_cubiertas": list(range(1, 46)),
            "es_abono_parcial": False, "encargado": {"name": "Administrador", "email": "admin@prueba.com"},
            "nota": None, "medio": "efectivo",
        }],
    })
    print("ok   base de pruebas lista con un pago antiguo a medianoche UTC y una entrega de la versión anterior")


def fase1():
    legado = db.payments.find_one({"participante_id": "legado"})
    ok(legado["fecha"].hour == 12 and legado["fecha"].day == 1,
       "pago antiguo a medianoche pasó a 12:00 UTC del mismo día")
    db.payments.delete_one({"_id": legado["_id"]})

    anio = datetime.now(timezone.utc).year
    viejo = db.participants.find_one({"cedula": "9001"})
    vid = str(viejo["_id"])
    ins = db.inscripciones.find_one({"participante_id": vid, "anio": anio})
    recuperados = list(db.payments.find({"participante_id": vid}))
    ok(len(recuperados) == 1 and recuperados[0]["monto"] == 4500000 and recuperados[0]["anio"] == anio,
       "migración: los pagos borrados por la entrega anterior se recuperan en su año")
    ok(ins and ins["entregado"] and ins["monto_entregado"] == 5040000 and ins["cuota_semanal"] == 100000,
       "migración: la persona queda inscrita en el año como entregada con lo que recibió")
    ok("retirado" not in viejo and "ciclo_actual" not in viejo, "migración: el participante queda sin los campos viejos")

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
        "encargado_id": "x", "fecha": datetime(2026, 6, 1, 12, tzinfo=timezone.utc), "anio": anio,
    } for _ in range(extra)])
    esperado = 1000 * (extra + 1)
    entregado_viejo = 4500000

    r = requests.get(f"{API}/admin/stats", headers=h, timeout=60)
    ok(r.json()["total_recaudado"] == esperado + entregado_viejo,
       f"total recaudado con {extra + 1} pagos + lo del entregado = {r.json()['total_recaudado']}")
    ok(r.json()["total_entregado"] == 5040000 and r.json()["participantes_entregados"] == 1,
       "las tarjetas cuentan lo ya entregado (antes se restaba del total)")

    lista = {x["_id"]: x for x in requests.get(f"{API}/admin/participants", headers=h, timeout=60).json()}
    ok(lista[pid]["total_pagado"] == esperado, "total pagado del participante incluye todos los pagos")
    ok(lista[vid]["estado"] == "entregado" and lista[vid]["total_pagado"] == 4500000 and lista[vid]["total_a_recibir"] == 5040000,
       "el entregado sigue en la lista con lo que pagó y lo que recibió")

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
    anio_ciclo = ajustes["anio"]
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
    det = get(f"/admin/participants/{carla}").json()
    ok(det["estado"] == "entregado" and det["total_pagado"] == 50000 and len(det["payments"]) == 2,
       "tras la entrega sus pagos siguen ahí y queda como entregada")
    ok(round(get("/admin/stats").json()["total_entregado"]) == 5040000 + 51500, "la tarjeta Entregado suma la entrega")
    pago_carla = det["payments"][0]["_id"]
    ok(requests.delete(f"{API}/admin/payments/{pago_carla}", headers=h, timeout=30).status_code == 400,
       "no se pueden borrar pagos de un ciclo ya entregado")
    r = get(f"/admin/export/comprobante/{carla}")
    ok(r.status_code == 200 and r.content[:4] == b"%PDF", "comprobante de entrega en PDF")
    ok(get(f"/admin/export/comprobante/{beto}").status_code == 400, "sin entrega no hay comprobante")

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
    ok(post("/admin/deshacer-entrega", json={"participante_id": ana, "anio": anio_ciclo, "confirmacion": "no"}).status_code == 400,
       "deshacer entrega pide escribir DESHACER")
    ok(post("/admin/deshacer-entrega", json={"participante_id": ana, "anio": anio_ciclo, "confirmacion": "DESHACER"}).status_code == 200
       and pagar(ana).status_code == 200,
       "al deshacer la entrega vuelve a quedar por entregar y puede pagar")
    ok(db.delivery_cycles.count_documents({"participante_id": ana}) == 0, "deshacer borra el registro de esa entrega")

    # Estadísticas por estado
    dora = nuevo("Dora", "2004")
    post(f"/admin/participants/{dora}/congelar")
    st = get("/admin/stats").json()
    ok(st["participantes_congelados"] == 1 and st["participantes_entregados"] == 2, "estadísticas cuentan congelados y entregados")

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

    # Eliminar de verdad (pide escribir ELIMINAR)
    eva = nuevo("Eva", "2005")
    pagar(eva)
    ok(post(f"/admin/participants/{eva}/eliminar", json={"confirmacion": "eliminar?"}).status_code == 400,
       "eliminar sin escribir ELIMINAR se rechaza")
    ok(post(f"/admin/participants/{eva}/eliminar", json={"confirmacion": "ELIMINAR"}).status_code == 200
       and db.participants.find_one({"_id": ObjectId(eva)}) is None
       and db.payments.count_documents({"participante_id": eva}) == 0
       and db.inscripciones.count_documents({"participante_id": eva}) == 0,
       "eliminar borra a la persona con sus pagos")
    ok(db.audit_logs.find_one({"action": "delete", "entity_id": eva})["details"]["pagos_borrados"] == 1,
       "la eliminación queda en la auditoría con lo que se borró")

    ciclos_por_anio(h, anio_ciclo, carla=carla, beto=beto, ana=ana)


def ciclos_por_anio(h, anio, carla, beto, ana):
    """Cada año es un ciclo: al iniciar el siguiente, todo arranca en 0 y el anterior se conserva."""
    def post(ruta, **kw):
        return requests.post(f"{API}{ruta}", headers=h, timeout=30, **kw)

    def get(ruta, **kw):
        return requests.get(f"{API}{ruta}", headers=h, timeout=60, **kw)

    antes = get("/admin/stats").json()
    r = get("/admin/export/cierre")
    ok(r.status_code == 200 and r.content[:4] == b"%PDF", "resumen del cierre del ciclo en PDF")

    siguiente = anio + 1
    r = post("/admin/ciclos", json={"anio": siguiente, "semanas_ciclo": 45})
    ok(r.status_code == 200 and r.json()["inscritos"] >= 5, f"iniciar ciclo {siguiente} copia a los participantes ({r.json().get('inscritos')})")
    ok(post("/admin/ciclos", json={"anio": siguiente}).status_code == 400, "no se puede crear dos veces el mismo ciclo")
    ciclos = get("/admin/ciclos").json()
    ok(ciclos[0]["anio"] == siguiente and ciclos[0]["actual"] and ciclos[0]["fecha_inicio_ciclo"].startswith(f"{siguiente}-01-0"),
       f"el ciclo nuevo queda como actual y empieza el primer lunes ({ciclos[0]['fecha_inicio_ciclo']})")

    nuevo = get("/admin/stats").json()
    ok(nuevo["anio"] == siguiente and nuevo["total_recaudado"] == 0 and nuevo["total_entregado"] == 0,
       "el ciclo nuevo arranca en 0")
    viejo = get("/admin/stats", params={"anio": anio}).json()
    ok(viejo["total_recaudado"] == antes["total_recaudado"] and viejo["total_entregado"] == antes["total_entregado"],
       "el año anterior se sigue viendo igual (recaudado y entregado)")
    lista_vieja = {p["_id"]: p for p in get("/admin/participants", params={"anio": anio}).json()}
    ok(lista_vieja[carla]["estado"] == "entregado", "en el año anterior se ve quién ya recibió")

    # La cuota puede cambiar en el nuevo ciclo aunque tenga pagos en el anterior
    r = requests.put(f"{API}/admin/participants/{carla}", headers=h, timeout=30, json={"nombre": "Carla", "cuota_semanal": 20000})
    ok(r.status_code == 200, "en el ciclo nuevo se puede cambiar la cuota")
    lista = {p["_id"]: p for p in get("/admin/participants").json()}
    ok(lista[carla]["cuota_semanal"] == 20000 and lista[carla]["estado"] == "activo" and lista[carla]["total_pagado"] == 0,
       "en el ciclo nuevo la persona arranca activa, en 0 y con su nueva cuota")
    lista_vieja = {p["_id"]: p for p in get("/admin/participants", params={"anio": anio}).json()}
    ok(lista_vieja[carla]["cuota_semanal"] == 10000, "la cuota del año anterior no cambia")

    r = post("/admin/payments", json={"participante_id": carla, "monto": 20000, "fecha": f"{siguiente}-01-09"})
    ok(r.status_code == 200 and r.json()["anio"] == siguiente, "los pagos nuevos van al ciclo actual")
    r = post("/admin/payments", json={"participante_id": beto, "monto": 5000, "anio": anio})
    ok(r.status_code == 200 and r.json()["anio"] == anio, "todavía se puede registrar un pago atrasado del año anterior")
    ok(post("/admin/payments", json={"participante_id": carla, "monto": 1000, "anio": anio}).status_code == 400,
       "al año anterior de quien ya recibió no se le registran pagos")

    # Quitar del ciclo a quien no sigue, e inscribirlo de nuevo
    ok(post(f"/admin/participants/{ana}/quitar-del-ciclo").status_code == 200
       and all(p["_id"] != ana for p in get("/admin/participants").json()),
       "quitar del ciclo nuevo a quien no sigue")
    ok(post(f"/admin/participants/{carla}/quitar-del-ciclo").status_code == 400, "no se quita a quien ya pagó en el ciclo")
    ok(post(f"/admin/participants/{ana}/inscribir", json={"anio": siguiente, "cuota_semanal": 15000}).status_code == 200
       and any(p["_id"] == ana and p["cuota_semanal"] == 15000 for p in get("/admin/participants").json()),
       "inscribirlo de nuevo con otra cuota")
    login = requests.post(f"{API}/auth/participant/login", json={"cedula": "2003"}, timeout=30).json()
    ok(login["anio"] == siguiente and len(login["cycles"]) == 1, "el participante ve su ciclo actual y su historial de entregas")

    # Entrega con un interés distinto al del reglamento (el administrador decide)
    det = get(f"/admin/participants/{beto}", params={"anio": anio}).json()
    pagado, regla = det["total_pagado"], det["interes_rate"]
    ok(post("/admin/mark-delivered", json={"participante_id": beto, "anio": anio, "tasa": 1.5}).status_code == 422,
       "un interés mayor a 100% se rechaza")
    antes = get("/admin/stats", params={"anio": anio}).json()
    r = post("/admin/mark-delivered", json={"participante_id": beto, "anio": anio, "tasa": 0.15})
    ok(r.status_code == 200 and abs(r.json()["monto_entregado"] - pagado * 1.15) < 0.01 and r.json()["tasa"] == 0.15,
       f"entrega con interés especial del 15% ({r.json().get('monto_entregado')})")
    det = get(f"/admin/participants/{beto}", params={"anio": anio}).json()
    ok(det["estado"] == "entregado" and det["interes_rate"] == 0.15 and det["tasa_especial"]
       and abs(det["total_a_recibir"] - pagado * 1.15) < 0.01,
       "el detalle muestra lo que se entregó y que fue con interés especial")
    despues = get("/admin/stats", params={"anio": anio}).json()
    ok(abs(despues["total_a_entregar"] - antes["total_a_entregar"] - pagado * (0.15 - regla)) < 0.01
       and abs(despues["total_entregado"] - antes["total_entregado"] - pagado * 1.15) < 0.01,
       "Total a entregar y Entregado cuadran con el interés que se usó de verdad")
    ok(db.delivery_cycles.find_one({"participante_id": beto, "anio": anio})["tasa_reglamento"] == regla,
       "queda guardado cuál era el interés del reglamento")
    r = get(f"/admin/export/comprobante/{beto}", params={"anio": anio})
    ok(r.status_code == 200 and r.content[:4] == b"%PDF", "comprobante con interés especial")

    permisos_staff(h, anio, carla)


def permisos_staff(h, anio, participante):
    """El staff hace todo menos manejar usuarios y ver la auditoría."""
    r = requests.post(f"{API}/admin/staff", headers=h, timeout=30,
                      json={"email": "staff@prueba.com", "password": "clave-staff-1", "name": "Staff"})
    ok(r.status_code == 200, "el administrador crea un usuario staff")
    staff_id = r.json()["_id"]
    r = login("Staff@Prueba.com", "clave-staff-1 ")
    ok(r.status_code == 200, "el staff entra aunque el celular ponga mayúsculas en el correo o un espacio al final")
    hs = {"Authorization": f"Bearer {r.json()['access_token']}"}

    def post(ruta, **kw):
        return requests.post(f"{API}{ruta}", headers=hs, timeout=30, **kw)

    r = post("/admin/participants", json={"nombre": "Del Staff", "cedula": "3001", "cuota_semanal": 10000, "anio": anio})
    pid = r.json()["_id"]
    post("/admin/payments", json={"participante_id": pid, "monto": 10000, "anio": anio})
    ok(post(f"/admin/participants/{pid}/congelar", params={"anio": anio}).status_code == 200
       and post(f"/admin/participants/{pid}/descongelar", params={"anio": anio}).status_code == 200, "el staff congela y descongela")
    r = post("/admin/mark-delivered", json={"participante_id": pid, "anio": anio, "tasa": 0.15})
    ok(r.status_code == 200 and abs(r.json()["monto_entregado"] - 11500) < 0.01, "el staff registra entregas")
    ok(db.delivery_cycles.find_one({"participante_id": pid})["entregado_por"] == "Staff", "queda guardado que la entrega la hizo el staff")
    ok(post("/admin/deshacer-entrega", json={"participante_id": pid, "anio": anio, "confirmacion": "DESHACER"}).status_code == 200,
       "el staff deshace entregas")
    ok(post(f"/admin/participants/{pid}/archivar").status_code == 200 and post(f"/admin/participants/{pid}/restaurar").status_code == 200,
       "el staff archiva y restaura")
    ok(post(f"/admin/participants/{pid}/eliminar", json={"confirmacion": "ELIMINAR"}).status_code == 200, "el staff elimina participantes")
    cfg = requests.get(f"{API}/admin/settings", headers=hs, params={"anio": anio}, timeout=30).json()
    r = requests.put(f"{API}/admin/settings", headers=hs, timeout=30, json={"anio": anio, "interes_rate": cfg["interes_rate"]})
    ok(r.status_code == 200, "el staff cambia la configuración del ciclo")

    ok(post("/admin/staff", json={"email": "otro@prueba.com", "password": "clave-otro-1", "name": "Otro"}).status_code == 403,
       "el staff NO crea usuarios")
    ok(requests.get(f"{API}/admin/staff", headers=hs, timeout=30).status_code == 403, "el staff NO ve la lista de usuarios")
    ok(requests.put(f"{API}/admin/staff/{staff_id}/password", headers=hs, timeout=30, json={"new_password": "otra-clave-1"}).status_code == 403
       and requests.delete(f"{API}/admin/staff/{staff_id}", headers=hs, timeout=30).status_code == 403,
       "el staff NO cambia contraseñas ni elimina usuarios")
    ok(requests.get(f"{API}/admin/audit-logs", headers=hs, timeout=30).status_code == 403, "el staff NO ve la auditoría")


def fase2():
    ok(login(ADMIN, CLAVE_INICIAL).status_code == 401, "tras reiniciar, la contraseña vieja ya no sirve")
    ok(login(ADMIN, CLAVE_NUEVA).status_code == 200, "tras reiniciar, se conserva la contraseña cambiada")
    vid = str(db.participants.find_one({"cedula": "9001"})["_id"])
    ok(db.payments.count_documents({"participante_id": vid}) == 1 and db.inscripciones.count_documents({"participante_id": vid}) == 2,
       "al reiniciar, la migración no duplica pagos ni inscripciones")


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

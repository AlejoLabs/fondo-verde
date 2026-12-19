"""Resumen de una COPIA de los datos (lo usa .github/workflows/revisar-copia-datos.yml de Fondo-Ahorro).

  python tests/revisar_datos.py antes     resumen de los datos tal como llegaron
  python tests/revisar_datos.py despues   resumen después de la migración a ciclos por año

Solo se corre contra una base cuyo nombre contiene "prueba". Imprime totales y,
si BUSCAR tiene un nombre, el detalle de esa persona.
"""
import os
import re
import sys
from collections import Counter, defaultdict

from pymongo import MongoClient

DB_NAME = os.environ["DB_NAME"]
assert "prueba" in DB_NAME, "solo se corre contra una copia de pruebas"
db = MongoClient(os.environ["MONGO_URL"])[DB_NAME]
BUSCAR = os.environ.get("BUSCAR", "").strip()


def pesos(n):
    return f"${n:,.0f}".replace(",", ".")


def titulo(t):
    print(f"\n=== {t} ===")


def ajustes():
    s = db.settings.find_one({"_id": "global"}) or {}
    return {k: s.get(k) for k in ("interes_rate", "semanas_ciclo", "fecha_inicio_ciclo",
                                  "tasa_congelado", "semanas_congelar", "ciclo_actual")}


def persona(nombre_parcial):
    titulo(f"Persona: '{nombre_parcial}'")
    for p in db.participants.find({"nombre": {"$regex": re.escape(nombre_parcial), "$options": "i"}}):
        pid = str(p["_id"])
        pagos = list(db.payments.find({"participante_id": pid}))
        print(f"- {p.get('nombre')} ({p.get('codigo')}) cuota={pesos(p.get('cuota_semanal', 0))} "
              f"congelado={p.get('congelado')} retirado={p.get('retirado')} archivado={p.get('archivado')} "
              f"ciclo_actual={p.get('ciclo_actual')} fecha_inicio={p.get('fecha_inicio')}")
        por_anio = defaultdict(lambda: [0, 0])
        for x in pagos:
            a = x.get("anio", "sin año")
            por_anio[a][0] += 1
            por_anio[a][1] += x.get("monto", 0)
        for a, (n, t) in sorted(por_anio.items(), key=lambda kv: str(kv[0])):
            print(f"    pagos {a}: {n} pagos, {pesos(t)}")
        if not pagos:
            print("    pagos actuales: ninguno")
        for c in db.delivery_cycles.find({"participante_id": pid}).sort("fecha_entrega", 1):
            snap = c.get("payments_snapshot", [])
            print(f"    entrega ciclo #{c.get('ciclo_numero')} anio={c.get('anio')} tipo={c.get('tipo_entrega', 'final')} "
                  f"fecha={c.get('fecha_entrega')} pagos_guardados={len(snap)} "
                  f"suma_guardada={pesos(sum(s.get('monto', 0) for s in snap))} "
                  f"total_pagado={pesos(c.get('total_pagado', 0))} entregado={pesos(c.get('monto_entregado', 0))}")
        for i in db.inscripciones.find({"participante_id": pid}).sort("anio", 1) if "inscripciones" in db.list_collection_names() else []:
            print(f"    inscripción {i['anio']}: cuota={pesos(i.get('cuota_semanal', 0))} "
                  f"entregado={i.get('entregado')} tipo={i.get('tipo_entrega')} monto={pesos(i.get('monto_entregado') or 0)} "
                  f"congelado={i.get('congelado')} retirado={i.get('retirado')}")


def antes():
    titulo("Ajustes")
    print(ajustes())
    titulo("Conteos")
    parts = list(db.participants.find())
    print(f"participantes: {len(parts)} (archivados {sum(1 for p in parts if p.get('archivado'))}, "
          f"congelados {sum(1 for p in parts if p.get('congelado'))}, retirados {sum(1 for p in parts if p.get('retirado'))})")
    pagos = list(db.payments.find({}, {"monto": 1, "fecha": 1, "participante_id": 1}))
    print(f"pagos actuales: {len(pagos)} por {pesos(sum(p.get('monto', 0) for p in pagos))}")
    print(f"usuarios (admin/encargados): {db.users.count_documents({})}")
    ciclos = list(db.delivery_cycles.find())
    print(f"entregas registradas: {len(ciclos)}")

    titulo("Entregas por año de entrega")
    por = defaultdict(lambda: Counter())
    for c in ciclos:
        a = c["fecha_entrega"].year if c.get("fecha_entrega") else "?"
        por[a]["n"] += 1
        por[a]["pagado"] += c.get("total_pagado", 0)
        por[a]["entregado"] += c.get("monto_entregado", 0)
        por[a][c.get("tipo_entrega", "final")] += 1
        por[a]["sin_snapshot"] += 0 if c.get("payments_snapshot") else 1
    for a, v in sorted(por.items(), key=lambda kv: str(kv[0])):
        print(f"{a}: {v['n']} entregas, pagado {pesos(v['pagado'])}, entregado {pesos(v['entregado'])}, "
              f"final={v['final']} anticipado={v['anticipado']} sin_pagos_guardados={v['sin_snapshot']}")

    titulo("Casos especiales")
    por_persona = defaultdict(list)
    for c in ciclos:
        por_persona[c["participante_id"]].append(c)
    dobles = {pid: cs for pid, cs in por_persona.items()
              if len({c["fecha_entrega"].year for c in cs if c.get("fecha_entrega")}) < len(cs)}
    print(f"personas con más de una entrega en el mismo año: {len(dobles)}")
    despues_de_entrega = 0
    for pid, cs in por_persona.items():
        ultima = max(c["fecha_entrega"] for c in cs if c.get("fecha_entrega"))
        despues_de_entrega += sum(1 for p in pagos if p["participante_id"] == pid and p.get("fecha") and
                                  p["fecha"].replace(tzinfo=None) > ultima.replace(tzinfo=None))
    print(f"pagos registrados DESPUÉS de la última entrega de esa persona: {despues_de_entrega}")
    sin_dueno = sum(1 for c in ciclos if not db.participants.find_one({"_id": __import__('bson').ObjectId(c['participante_id'])}))
    print(f"entregas de personas que ya no existen: {sin_dueno}")
    fechas = sorted(p["fecha"] for p in pagos if p.get("fecha"))
    if fechas:
        print(f"pagos actuales van del {fechas[0].date()} al {fechas[-1].date()}")

    if BUSCAR:
        persona(BUSCAR)


def despues():
    titulo("Ajustes después")
    print(ajustes())
    titulo("Ciclos")
    for c in db.ciclos.find().sort("anio", 1):
        ins = list(db.inscripciones.find({"anio": c["anio"]}))
        pagos = list(db.payments.find({"anio": c["anio"]}, {"monto": 1}))
        entregados = [i for i in ins if i.get("entregado")]
        print(f"{c['anio']}: semanas={c.get('semanas_ciclo')} inicio={c.get('fecha_inicio_ciclo')} tasa={c.get('interes_rate')} | "
              f"inscritos {len(ins)}, pagos {len(pagos)} por {pesos(sum(p.get('monto', 0) for p in pagos))}, "
              f"entregados {len(entregados)} por {pesos(sum(i.get('monto_entregado') or 0 for i in entregados))}")
    sin_anio = db.payments.count_documents({"anio": {"$exists": False}})
    print(f"pagos sin año: {sin_anio}")
    total = sum(p.get("monto", 0) for p in db.payments.find({}, {"monto": 1}))
    print(f"total de pagos guardados (todos los años): {pesos(total)}")
    restaurados = db.payments.count_documents({"restaurado_de_entrega": {"$exists": True}})
    print(f"pagos recuperados de entregas: {restaurados}")
    if BUSCAR:
        persona(BUSCAR)


if __name__ == "__main__":
    {"antes": antes, "despues": despues}[sys.argv[1]]()

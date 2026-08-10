#!/usr/bin/env python3
"""Seed script to create random participants with cedulas 1, 2, 3... and random payments."""
import os
import sys
import random
import requests
from datetime import datetime, timedelta

API_URL = open('/tmp/api_url.txt').read().strip()
TOKEN = open('/tmp/admin_token.txt').read().strip()

headers = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {TOKEN}"
}

NOMBRES = [
    "Ana Martínez", "Carlos Ramírez", "María González", "Juan Pérez",
    "Laura Castro", "Diego Hernández", "Sofía Rodríguez", "Andrés Torres",
    "Valentina López", "Sebastián Vargas", "Isabella Moreno", "Mateo Jiménez",
    "Camila Ortiz", "Daniel Sánchez", "Lucía Herrera"
]

CUOTAS = [50000, 100000, 150000, 200000, 250000, 300000]
TELEFONOS_PREFIX = "3"

NUM_PARTICIPANTES = 10  # cedulas 1..10
START_DATE = datetime(2026, 1, 6)  # First Monday of 2026

print(f"Creating {NUM_PARTICIPANTES} participants with random data...")

created_participants = []

for i in range(1, NUM_PARTICIPANTES + 1):
    nombre = random.choice(NOMBRES)
    cuota = random.choice(CUOTAS)
    telefono = TELEFONOS_PREFIX + "".join([str(random.randint(0, 9)) for _ in range(9)])

    payload = {
        "cedula": str(i),
        "nombre": nombre,
        "cuota_semanal": cuota,
        "telefono": telefono
    }
    r = requests.post(f"{API_URL}/api/admin/participants", json=payload, headers=headers)
    if r.status_code == 200:
        data = r.json()
        created_participants.append(data)
        print(f"  ✓ {i}: {nombre} (cuota: ${cuota:,})")
    else:
        print(f"  ✗ {i}: {r.text}")

print(f"\nCreating random payments for each participant...")

for p in created_participants:
    pid = p["_id"]
    cuota = p["cuota_semanal"]
    # Random number of payment events: 0 to 8
    num_pagos = random.randint(0, 8)

    for j in range(num_pagos):
        # Some payments are partial, some are full, some cover multiple weeks
        scenario = random.choice([
            "full",      # exact cuota
            "full",
            "double",    # 2 weeks
            "partial",   # half cuota
            "triple",    # 3 weeks
            "small",     # small abono
        ])

        if scenario == "full":
            monto = cuota
        elif scenario == "double":
            monto = cuota * 2
        elif scenario == "triple":
            monto = cuota * 3
        elif scenario == "partial":
            monto = cuota // 2
        elif scenario == "small":
            monto = random.randint(10000, cuota // 3)

        # Random date in last 8 weeks
        days_ago = random.randint(j * 5, j * 7 + 14)
        fecha = (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d")

        payload = {
            "participante_id": pid,
            "monto": monto,
            "fecha": fecha,
            "nota": random.choice([None, None, None, "Pago recibido en efectivo", "Transferencia", "Pago atrasado"])
        }
        r = requests.post(f"{API_URL}/api/admin/payments", json=payload, headers=headers)
        if r.status_code != 200:
            print(f"  ✗ Payment for {p['nombre']}: {r.text}")

    print(f"  ✓ {p['nombre']} (cédula {p['cedula']}): {num_pagos} pagos creados")

print("\n✅ Done! Test data created.")
print(f"Login as participant with cédula 1, 2, 3... up to {NUM_PARTICIPANTES}")

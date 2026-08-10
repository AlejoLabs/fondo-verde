import os
import pytest
import requests
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://fondo-manager.preview.emergentagent.com').rstrip('/')
ADMIN_EMAIL = os.environ.get('ADMIN_EMAIL', 'admin@fondoverde.com')
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'admin123')


@pytest.fixture(scope="module")
def admin_session():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def created_ids():
    return {"participants": [], "payments": [], "staff": []}


# Auth tests
def test_admin_login_success():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200
    data = r.json()
    assert data["email"] == ADMIN_EMAIL
    assert data["role"] == "admin"


def test_admin_login_invalid():
    r = requests.post(f"{BASE_URL}/api/auth/admin/login", json={"email": ADMIN_EMAIL, "password": "wrong"})
    assert r.status_code == 401


def test_auth_me(admin_session):
    r = admin_session.get(f"{BASE_URL}/api/auth/me")
    assert r.status_code == 200
    assert r.json()["email"] == ADMIN_EMAIL


def test_unauthenticated_access():
    r = requests.get(f"{BASE_URL}/api/admin/participants")
    assert r.status_code == 401


# Participants CRUD
def test_create_participant(admin_session, created_ids):
    cedula = f"TEST{uuid.uuid4().hex[:8]}"
    payload = {"cedula": cedula, "nombre": "TEST Participante", "cuota_semanal": 100.0, "telefono": "555-1234"}
    r = admin_session.post(f"{BASE_URL}/api/admin/participants", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["cedula"] == cedula
    assert data["cuota_semanal"] == 100.0
    created_ids["participants"].append(data["_id"])
    created_ids["test_cedula"] = cedula


def test_create_participant_duplicate(admin_session, created_ids):
    cedula = created_ids["test_cedula"]
    r = admin_session.post(f"{BASE_URL}/api/admin/participants", json={"cedula": cedula, "nombre": "Dup", "cuota_semanal": 50.0})
    assert r.status_code == 400


def test_get_participants(admin_session, created_ids):
    r = admin_session.get(f"{BASE_URL}/api/admin/participants")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    pid = created_ids["participants"][0]
    found = [p for p in data if p["_id"] == pid]
    assert len(found) == 1
    assert "total_pagado" in found[0]
    assert "ganancia_final" in found[0]


def test_get_participant_detail(admin_session, created_ids):
    pid = created_ids["participants"][0]
    r = admin_session.get(f"{BASE_URL}/api/admin/participants/{pid}")
    assert r.status_code == 200
    data = r.json()
    assert data["_id"] == pid
    assert "payments" in data


def test_update_participant(admin_session, created_ids):
    pid = created_ids["participants"][0]
    r = admin_session.put(f"{BASE_URL}/api/admin/participants/{pid}", json={"cuota_semanal": 150.0})
    assert r.status_code == 200
    # Verify persistence
    r2 = admin_session.get(f"{BASE_URL}/api/admin/participants/{pid}")
    assert r2.json()["cuota_semanal"] == 150.0


# Payments CRUD
def test_create_payment(admin_session, created_ids):
    pid = created_ids["participants"][0]
    r = admin_session.post(f"{BASE_URL}/api/admin/payments", json={"participante_id": pid, "monto": 100.0, "semana": 1, "nota": "TEST pago"})
    assert r.status_code == 200
    data = r.json()
    assert data["monto"] == 100.0
    created_ids["payments"].append(data["_id"])


def test_create_payment_second(admin_session, created_ids):
    pid = created_ids["participants"][0]
    r = admin_session.post(f"{BASE_URL}/api/admin/payments", json={"participante_id": pid, "monto": 50.0, "semana": 2})
    assert r.status_code == 200
    created_ids["payments"].append(r.json()["_id"])


def test_payment_calculations(admin_session, created_ids):
    pid = created_ids["participants"][0]
    r = admin_session.get(f"{BASE_URL}/api/admin/participants/{pid}")
    data = r.json()
    assert data["total_pagado"] == 150.0
    assert abs(data["ganancia_final"] - 18.0) < 0.01
    assert abs(data["total_a_recibir"] - 168.0) < 0.01


def test_update_payment(admin_session, created_ids):
    payment_id = created_ids["payments"][0]
    r = admin_session.put(f"{BASE_URL}/api/admin/payments/{payment_id}", json={"monto": 200.0})
    assert r.status_code == 200


def test_get_all_payments(admin_session):
    r = admin_session.get(f"{BASE_URL}/api/admin/payments")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_delete_payment(admin_session, created_ids):
    payment_id = created_ids["payments"][-1]
    r = admin_session.delete(f"{BASE_URL}/api/admin/payments/{payment_id}")
    assert r.status_code == 200


# Stats
def test_stats(admin_session):
    r = admin_session.get(f"{BASE_URL}/api/admin/stats")
    assert r.status_code == 200
    data = r.json()
    for key in ["total_participantes", "total_recaudado", "ganancia_total", "total_a_entregar"]:
        assert key in data


# Participant login (cedula only)
def test_participant_login(created_ids):
    cedula = created_ids["test_cedula"]
    r = requests.post(f"{BASE_URL}/api/auth/participant/login", json={"cedula": cedula})
    assert r.status_code == 200
    assert r.json()["cedula"] == cedula


def test_participant_login_not_found():
    r = requests.post(f"{BASE_URL}/api/auth/participant/login", json={"cedula": "NONEXISTENT_XYZ"})
    assert r.status_code == 404


def test_participant_info_public(created_ids):
    cedula = created_ids["test_cedula"]
    r = requests.get(f"{BASE_URL}/api/participant/{cedula}")
    assert r.status_code == 200
    data = r.json()
    assert "total_pagado" in data
    assert "ganancia_final" in data
    assert "payments" in data


# Staff creation (admin only)
def test_create_staff(admin_session, created_ids):
    email = f"teststaff_{uuid.uuid4().hex[:6]}@test.com"
    r = admin_session.post(f"{BASE_URL}/api/admin/staff", json={"email": email, "password": "staff123", "name": "TEST Staff"})
    assert r.status_code == 200
    data = r.json()
    assert data["email"] == email
    assert data["role"] == "staff"
    created_ids["staff"].append(data["_id"])


def test_get_staff(admin_session):
    r = admin_session.get(f"{BASE_URL}/api/admin/staff")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


# Mark delivered (admin only)
def test_mark_delivered(admin_session, created_ids):
    pid = created_ids["participants"][0]
    r = admin_session.post(f"{BASE_URL}/api/admin/mark-delivered", json={"participante_id": pid, "monto_entregado": 168.0})
    assert r.status_code == 200


# Cleanup
def test_zz_cleanup_delete_participant(admin_session, created_ids):
    for pid in created_ids["participants"]:
        r = admin_session.delete(f"{BASE_URL}/api/admin/participants/{pid}")
        assert r.status_code in [200, 404]


# Logout
def test_zz_logout(admin_session):
    r = admin_session.post(f"{BASE_URL}/api/auth/logout")
    assert r.status_code == 200

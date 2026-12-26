from datetime import date
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Diagnosis, Medication, User, Visit
from app.services.records import get_patient_for_user
from tests.conftest import extract_csrf, login_as


def test_patient_isolation_db_and_routes(
    client: TestClient, db_session: Session, seeded_users: dict[str, User]
) -> None:
    """Patient A can only query Patient A, sees no clinical data, and cannot access staff/doctor/other routes."""
    pa = seeded_users["patient_a"]
    pb = seeded_users["patient_b"]

    # Add clinical data for both patients to ensure Phase 1 patient view hides all clinical data
    v_a = Visit(
        patient_id=pa.patient_id,
        visit_date=date(2026, 12, 20),
        chief_complaint="Secret Alpha Complaint",
        verification_status="verified",
    )
    v_b = Visit(
        patient_id=pb.patient_id,
        visit_date=date(2026, 12, 20),
        chief_complaint="Secret Beta Complaint",
        verification_status="verified",
    )
    db_session.add_all([v_a, v_b])
    db_session.flush()
    db_session.add(Diagnosis(visit_id=v_a.id, name="Type 2 Diabetes"))
    db_session.add(Medication(visit_id=v_a.id, name="Metformin", dose="500 mg", timing="BD"))
    db_session.commit()

    # DB-level isolation check
    fetched_a = get_patient_for_user(db_session, pa)
    assert fetched_a is not None
    assert fetched_a.id == pa.patient_id
    assert fetched_a.id != pb.patient_id
    assert get_patient_for_user(db_session, seeded_users["staff"]) is None

    # Route-level check: Patient A sees only their name and "Your summary is not ready yet"
    target = login_as(client, "patient_a")
    assert target == "/patient"
    resp = client.get("/patient")
    assert resp.status_code == 200
    assert "Patient Alpha" in resp.text
    assert "Your summary is not ready yet" in resp.text
    assert "Patient Beta" not in resp.text
    assert "Secret Alpha Complaint" not in resp.text
    assert "Metformin" not in resp.text
    assert "Type 2 Diabetes" not in resp.text

    # Patient cannot access staff or doctor routes
    assert client.get("/staff").status_code == 403
    assert client.get("/doctor").status_code == 403


def test_role_separation_staff_cannot_access_doctor(
    client: TestClient, seeded_users: dict[str, User]
) -> None:
    login_as(client, "staff_test")
    assert client.get("/staff").status_code == 200
    assert client.get("/doctor").status_code == 403
    assert client.get("/patient").status_code == 403


def test_csrf_required_on_post(client: TestClient, seeded_users: dict[str, User]) -> None:
    login_as(client, "staff_test")
    resp = client.post(
        "/staff/visits",
        data={
            "patient_id": seeded_users["patient_a"].patient_id,
            "visit_date": "2026-12-26",
            "csrf_token": "invalid-token",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 403


def test_session_cookie_flags(client: TestClient, seeded_users: dict[str, User]) -> None:
    page = client.get("/login")
    csrf = extract_csrf(page.text)
    resp = client.post(
        "/login",
        data={"username": "staff_test", "password": "pw", "csrf_token": csrf},
        follow_redirects=False,
    )
    set_cookie = resp.headers.get("set-cookie", "").lower()
    assert "pvb_session=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie

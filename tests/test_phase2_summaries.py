from datetime import date, datetime, timezone
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.models import AuditLog, Diagnosis, Medication, Summary, User, Visit
from app.services.summaries import SUPPORTED_LANGUAGES, verify_summary_slots
from tests.conftest import extract_csrf, login_as


def _create_verified_visit(db: Session, patient_id: int, staff_id: int, follow_up: date | None = date(2027, 1, 15)) -> Visit:
    visit = Visit(
        patient_id=patient_id,
        visit_date=date(2026, 12, 24),
        chief_complaint="Diabetes & BP",
        follow_up_date=follow_up,
        verification_status="verified",
        verified_by=staff_id,
        verified_at=datetime.now(timezone.utc),
    )
    db.add(visit)
    db.flush()
    db.add(Diagnosis(visit_id=visit.id, name="Type 2 Diabetes Mellitus"))
    db.add(
        Medication(
            visit_id=visit.id,
            name="Levothyroxine",
            dose="50 mcg",
            timing="Morning",
            food_relation="empty_stomach",
            duration="30 days" if follow_up else None,
        )
    )
    db.add(
        Medication(
            visit_id=visit.id,
            name="Metformin",
            dose="500 mg",
            timing="BD",
            food_relation="after_food",
            duration="30 days",
        )
    )
    db.commit()
    return visit


def test_unapproved_and_rejected_summaries_never_visible_to_patient(
    client: TestClient, db_session: Session, seeded_users: dict[str, User]
) -> None:
    visit = _create_verified_visit(
        db_session, seeded_users["patient_a"].patient_id, seeded_users["staff"].id
    )

    # Doctor drafts summary
    login_as(client, "doctor_test")
    doc_page = client.get(f"/doctor/visits/{visit.id}")
    csrf = extract_csrf(doc_page.text)
    resp = client.post(
        f"/doctor/visits/{visit.id}/summaries/draft",
        data={"csrf_token": csrf, "language": "pa_gurmukhi"},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    summary = db_session.query(Summary).filter(Summary.visit_id == visit.id).first()
    assert summary is not None
    assert summary.status == "draft"

    # Patient logs in -> must NOT see draft text
    login_as(client, "patient_a")
    p_resp = client.get("/patient")
    assert p_resp.status_code == 200
    assert "Your summary is not ready yet" in p_resp.text
    assert "50 mcg" not in p_resp.text
    assert "Metformin" not in p_resp.text

    # Doctor rejects draft -> still never visible
    login_as(client, "doctor_test")
    doc_page = client.get(f"/doctor/visits/{visit.id}")
    csrf = extract_csrf(doc_page.text)
    client.post(
        f"/doctor/summaries/{summary.id}/reject",
        data={"csrf_token": csrf, "reason": "Need clearer wording"},
        follow_redirects=False,
    )
    login_as(client, "patient_a")
    p_resp2 = client.get("/patient")
    assert "Your summary is not ready yet" in p_resp2.text
    assert "Metformin" not in p_resp2.text


@pytest.mark.parametrize("language", SUPPORTED_LANGUAGES)
def test_draft_and_approve_all_languages_preserve_fixed_slots(
    client: TestClient, db_session: Session, seeded_users: dict[str, User], language: str
) -> None:
    visit = _create_verified_visit(
        db_session, seeded_users["patient_a"].patient_id, seeded_users["staff"].id
    )

    login_as(client, "doctor_test")
    doc_page = client.get(f"/doctor/visits/{visit.id}")
    csrf = extract_csrf(doc_page.text)
    client.post(
        f"/doctor/visits/{visit.id}/summaries/draft",
        data={"csrf_token": csrf, "language": language},
        follow_redirects=False,
    )

    summary = db_session.query(Summary).filter(Summary.visit_id == visit.id, Summary.language == language).first()
    assert summary is not None
    assert verify_summary_slots(visit, summary.full_text)
    assert "50 mcg" in summary.medicines_text
    assert "500 mg" in summary.medicines_text
    assert "2027-01-15" in summary.follow_up_text

    # Doctor edits & approves
    doc_page = client.get(f"/doctor/visits/{visit.id}")
    csrf = extract_csrf(doc_page.text)
    approve_resp = client.post(
        f"/doctor/summaries/{summary.id}/save",
        data={
            "csrf_token": csrf,
            "main_problems_text": summary.main_problems_text,
            "medicines_text": summary.medicines_text,
            "precautions_text": summary.precautions_text + " (Doctor reviewed)",
            "follow_up_text": summary.follow_up_text,
            "action": "approve",
        },
        follow_redirects=False,
    )
    assert approve_resp.status_code == 303

    # Patient A sees approved summary; Patient B does not
    login_as(client, "patient_a")
    pa_resp = client.get("/patient")
    assert "Doctor Approved" in pa_resp.text
    assert "50 mcg" in pa_resp.text
    assert "500 mg" in pa_resp.text
    assert "2027-01-15" in pa_resp.text
    assert "AI" in pa_resp.text

    login_as(client, "patient_b")
    pb_resp = client.get("/patient")
    assert "Your summary is not ready yet" in pb_resp.text
    assert "50 mcg" not in pb_resp.text


def test_cannot_draft_for_unverified_visit_and_cannot_strip_doses(
    client: TestClient, db_session: Session, seeded_users: dict[str, User]
) -> None:
    unverified = Visit(
        patient_id=seeded_users["patient_a"].patient_id,
        visit_date=date(2026, 12, 25),
        verification_status="pending_verification",
    )
    db_session.add(unverified)
    db_session.commit()

    login_as(client, "doctor_test")
    doc_page = client.get(f"/doctor/visits/{unverified.id}")
    csrf = extract_csrf(doc_page.text)
    resp = client.post(
        f"/doctor/visits/{unverified.id}/summaries/draft",
        data={"csrf_token": csrf, "language": "en"},
    )
    assert resp.status_code == 400

    # Verify slot-tampering check rejects missing dose on save/approve
    verified = _create_verified_visit(
        db_session, seeded_users["patient_a"].patient_id, seeded_users["staff"].id
    )
    doc_page = client.get(f"/doctor/visits/{verified.id}")
    csrf = extract_csrf(doc_page.text)
    client.post(
        f"/doctor/visits/{verified.id}/summaries/draft",
        data={"csrf_token": csrf, "language": "en"},
        follow_redirects=False,
    )
    summary = db_session.query(Summary).filter(Summary.visit_id == verified.id).first()
    doc_page = client.get(f"/doctor/visits/{verified.id}")
    csrf = extract_csrf(doc_page.text)
    tamper = client.post(
        f"/doctor/summaries/{summary.id}/save",
        data={
            "csrf_token": csrf,
            "main_problems_text": summary.main_problems_text,
            "medicines_text": "Levothyroxine without dose",
            "precautions_text": summary.precautions_text,
            "follow_up_text": summary.follow_up_text,
            "action": "approve",
        },
    )
    assert tamper.status_code == 400


def test_missing_information_is_stated_not_guessed(
    client: TestClient, db_session: Session, seeded_users: dict[str, User]
) -> None:
    visit = _create_verified_visit(
        db_session, seeded_users["patient_b"].patient_id, seeded_users["staff"].id, follow_up=None
    )
    login_as(client, "doctor_test")
    doc_page = client.get(f"/doctor/visits/{visit.id}")
    csrf = extract_csrf(doc_page.text)
    client.post(
        f"/doctor/visits/{visit.id}/summaries/draft",
        data={"csrf_token": csrf, "language": "hi"},
        follow_redirects=False,
    )
    summary = db_session.query(Summary).filter(Summary.visit_id == visit.id).first()
    assert "जानकारी उपलब्ध नहीं है" in summary.follow_up_text
    assert "जानकारी उपलब्ध नहीं है" in summary.medicines_text
    assert db_session.query(AuditLog).filter(AuditLog.action == "summary_drafted").count() >= 1

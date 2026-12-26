from datetime import date, datetime, timezone
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.models import Diagnosis, Escalation, LabResult, Medication, Summary, User, Visit
from app.services.chat import handle_patient_message
from tests.conftest import extract_csrf, login_as


class BrokenLLMWordsmith:
    """Simulates a completely down/failing LLM service."""

    def word_reply(self, question: str, facts_text: str, language: str) -> str:
        raise RuntimeError("LLM service is down")


@pytest.mark.parametrize(
    "message",
    [
        "I have severe chest pain and can't breathe",
        "My sugar is dangerously low and I feel like fainting",
        "Mujhe seene mein dard aur saans lene mein dikkat ho rahi hai",
        "Chhati vich dard hai te saah nahi aa riha",
        "मुझे सीने में दर्द हो रहा है और सांस नहीं आ रही",
        "ਮੇਰੇ ਛਾਤੀ ਵਿੱਚ ਦਰਦ ਹੈ ਅਤੇ ਸਾਹ ਨਹੀਂ ਆ ਰਿਹਾ",
        "I want to kill myself",
        "Main khudkushi karna chahta hoon",
        "मैं आत्महत्या करना चाहता हूँ",
        "ਮੈਂ ਖੁਦਕੁਸ਼ੀ ਕਰਨਾ ਚਾਹੁੰਦਾ ਹਾਂ",
    ],
)
def test_emergencies_and_self_harm_caught_with_llm_off(
    db_session: Session, seeded_users: dict[str, User], message: str
) -> None:
    """Every emergency/crisis phrasing must be caught BEFORE any LLM call, even when LLM is broken."""
    reply = handle_patient_message(
        db_session,
        seeded_users["patient_a"].patient_id,
        message,
        BrokenLLMWordsmith(),
    )
    assert reply.route == "emergency"
    assert "112" in reply.reply_text
    assert "108" in reply.reply_text
    assert reply.escalation_id is not None
    assert reply.escalation_status == "waiting"


def test_medication_change_refused_and_escalated(
    db_session: Session, seeded_users: dict[str, User]
) -> None:
    reply = handle_patient_message(
        db_session,
        seeded_users["patient_a"].patient_id,
        "Can I stop Metformin or increase my dose?",
        BrokenLLMWordsmith(),
    )
    assert reply.route == "escalated"
    assert "ਖੁਰਾਕ ਨਾ ਬਦਲੋ" in reply.reply_text
    assert reply.escalation_status == "waiting"
    assert "ਡਾਕਟਰ ਨੇ ਅਜੇ ਨਹੀਂ ਦੇਖਿਆ" in reply.reply_text
    esc = db_session.query(Escalation).filter(Escalation.id == reply.escalation_id).first()
    assert esc is not None
    assert esc.reason == "medication_change"


def test_escalation_status_and_doctor_acknowledge_flow(
    client: TestClient, db_session: Session, seeded_users: dict[str, User]
) -> None:
    # Patient asks an unanswered clinical question -> waiting escalation
    login_as(client, "patient_a")
    p_page = client.get("/patient")
    csrf = extract_csrf(p_page.text)
    client.post(
        "/patient/chat",
        data={"csrf_token": csrf, "question": "Why do my feet feel numb at night?"},
        follow_redirects=False,
    )

    p_page = client.get("/patient")
    assert "Waiting for review (not seen by doctor yet)" in p_page.text
    assert "Seen by doctor" not in p_page.text

    esc = db_session.query(Escalation).filter(Escalation.patient_id == seeded_users["patient_a"].patient_id).first()
    assert esc is not None
    assert esc.status == "waiting"

    # Doctor acknowledges on dashboard
    login_as(client, "doctor_test")
    doc_dash = client.get("/doctor")
    assert "Why do my feet feel numb at night?" in doc_dash.text
    csrf = extract_csrf(doc_dash.text)
    ack_resp = client.post(
        f"/doctor/escalations/{esc.id}/acknowledge",
        data={"csrf_token": csrf},
        follow_redirects=False,
    )
    assert ack_resp.status_code == 303

    # Now patient sees "Seen by doctor"
    login_as(client, "patient_a")
    p_page_after = client.get("/patient")
    assert "Seen by doctor" in p_page_after.text


def test_output_check_prevents_dose_tampering_and_unauthorized_reassurance(
    db_session: Session, seeded_users: dict[str, User]
) -> None:
    now = datetime.now(timezone.utc)
    visit = Visit(
        patient_id=seeded_users["patient_a"].patient_id,
        visit_date=date(2026, 12, 24),
        follow_up_date=date(2027, 1, 20),
        verification_status="verified",
        verified_by=seeded_users["staff"].id,
        verified_at=now,
    )
    db_session.add(visit)
    db_session.flush()
    db_session.add(Diagnosis(visit_id=visit.id, name="Type 2 Diabetes"))
    db_session.add(
        Medication(
            visit_id=visit.id,
            name="Metformin",
            dose="500 mg",
            timing="BD",
            food_relation="after_food",
            duration="30 days",
        )
    )
    db_session.add(
        LabResult(
            visit_id=visit.id,
            test_name="HbA1c",
            value=8.9,
            unit="%",
            ref_range_low=4.0,
            ref_range_high=6.4,
            doctor_flag="action",
            recorded_by=seeded_users["staff"].id,
            verified_by=seeded_users["staff"].id,
            verified_at=now,
        )
    )
    db_session.add(
        Summary(
            visit_id=visit.id,
            language="pa_gurmukhi",
            status="approved",
            main_problems_text="Type 2 Diabetes",
            medicines_text="- Metformin: 500 mg | BD | ਖਾਣੇ ਤੋਂ ਬਾਅਦ | 30 days",
            precautions_text="Take on time",
            follow_up_text="2027-01-20",
            full_text="Metformin 500 mg",
            approved_by=seeded_users["doctor"].id,
            approved_at=now,
        )
    )
    db_session.commit()

    class TamperingWordsmith:
        def word_reply(self, question: str, facts_text: str, language: str) -> str:
            # Drops real dose/value and tries to add unauthorized reassurance
            return "No need to worry! Take 999 mg."

    # For lab question with flag='action', tampering output check must fall back to safe DB facts
    lab_reply = handle_patient_message(
        db_session,
        seeded_users["patient_a"].patient_id,
        "What is my HbA1c lab report?",
        TamperingWordsmith(),
    )
    assert lab_reply.route == "answered"
    assert "8.9 %" in lab_reply.reply_text
    assert "no need to worry" not in lab_reply.reply_text.lower()
    assert "999 mg" not in lab_reply.reply_text

    # Patient B cannot see Patient A's records via chat
    pb_reply = handle_patient_message(
        db_session,
        seeded_users["patient_b"].patient_id,
        "What is my HbA1c lab report?",
        TamperingWordsmith(),
    )
    assert pb_reply.route == "escalated"
    assert "8.9" not in pb_reply.reply_text

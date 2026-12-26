from datetime import date, datetime, timezone
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.models import LabResult, TestInstruction, User, Visit
from app.services.labs import REASSURANCE_PHRASES_EN, explain_lab_result
from tests.conftest import login_as


def _make_lab(flag: str, value: float = 8.2) -> LabResult:
    return LabResult(
        visit_id=1,
        test_name="HbA1c",
        value=value,
        unit="%",
        ref_range_low=4.0,
        ref_range_high=6.4,
        doctor_flag=flag,
        recorded_by=1,
        verified_by=1,
        verified_at=datetime.now(timezone.utc),
    )


def test_all_four_doctor_flags_en() -> None:
    """Only normal_variation may reassure; repeat, action, and unreviewed must never reassure."""
    nv = explain_lab_result(_make_lab("normal_variation"), "en")
    assert "no need to worry" in nv.explanation.lower()
    assert nv.value == 8.2
    assert nv.unit == "%"
    assert "4.0 - 6.4 %" == nv.range_text

    for non_reassuring_flag in ("repeat", "action", "unreviewed"):
        explained = explain_lab_result(_make_lab(non_reassuring_flag), "en")
        lower = explained.explanation.lower()
        for phrase in REASSURANCE_PHRASES_EN:
            assert phrase not in lower
        assert "normal variation" not in lower

    assert "repeat" in explain_lab_result(_make_lab("repeat"), "en").explanation.lower()
    assert "action" in explain_lab_result(_make_lab("action"), "en").explanation.lower()
    assert "not reviewed" in explain_lab_result(_make_lab("unreviewed"), "en").explanation.lower()


@pytest.mark.parametrize("lang", ["pa_gurmukhi", "pa_roman", "hi"])
def test_all_four_flags_multilingual_reassurance_only_on_normal_variation(lang: str) -> None:
    nv = explain_lab_result(_make_lab("normal_variation"), lang)
    assert nv.explanation
    for flag in ("repeat", "action", "unreviewed"):
        other = explain_lab_result(_make_lab(flag), lang)
        assert other.explanation != nv.explanation
        assert "normal variation" not in other.explanation.lower()


def test_patient_view_shows_confirmed_labs_and_fasting_instructions_isolated(
    client: TestClient, db_session: Session, seeded_users: dict[str, User]
) -> None:
    now = datetime.now(timezone.utc)
    v_a = Visit(
        patient_id=seeded_users["patient_a"].patient_id,
        visit_date=date(2026, 12, 24),
        verification_status="verified",
        verified_by=seeded_users["staff"].id,
        verified_at=now,
    )
    v_b = Visit(
        patient_id=seeded_users["patient_b"].patient_id,
        visit_date=date(2026, 12, 24),
        verification_status="verified",
        verified_by=seeded_users["staff"].id,
        verified_at=now,
    )
    db_session.add_all([v_a, v_b])
    db_session.flush()

    # Confirmed lab + unconfirmed lab for Patient A
    db_session.add(
        LabResult(
            visit_id=v_a.id,
            test_name="HbA1c",
            value=7.5,
            unit="%",
            ref_range_low=4.0,
            ref_range_high=6.4,
            doctor_flag="unreviewed",
            recorded_by=seeded_users["staff"].id,
            verified_by=seeded_users["staff"].id,
            verified_at=now,
        )
    )
    db_session.add(
        LabResult(
            visit_id=v_a.id,
            test_name="HiddenUnconfirmedLab",
            value=99.0,
            unit="mg/dL",
            doctor_flag="normal_variation",
            recorded_by=seeded_users["staff"].id,
            verified_at=None,
        )
    )
    db_session.add(
        TestInstruction(
            visit_id=v_a.id,
            test_name="Fasting Blood Sugar",
            instruction_text="Fast 8-10 hours overnight, water only.",
        )
    )
    db_session.add(
        TestInstruction(
            visit_id=v_b.id,
            test_name="Patient B Secret Test",
            instruction_text="Secret B instruction",
        )
    )
    db_session.commit()

    login_as(client, "patient_a")
    resp = client.get("/patient")
    assert resp.status_code == 200
    assert "7.5 %" in resp.text
    assert "Fast 8-10 hours overnight, water only." in resp.text
    assert "HiddenUnconfirmedLab" not in resp.text
    assert "Patient B Secret Test" not in resp.text

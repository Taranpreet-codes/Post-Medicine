"""Seed script with fake demo users, 3 fake patients (diabetes & BP), and sample visits."""

from datetime import date, datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db import Base, SessionLocal, engine
from app.models import (
    Diagnosis,
    LabResult,
    Medication,
    Patient,
    TestInstruction,
    User,
    Visit,
)
from app.security import hash_password


def seed_database() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(User).first():
            print("Database already seeded. Skipping.")
            return

        staff = User(username="staff1", password_hash=hash_password("staff123"), role="staff")
        doctor = User(username="doctor1", password_hash=hash_password("doctor123"), role="doctor")
        db.add_all([staff, doctor])
        db.flush()

        p1 = Patient(
            full_name="Asha Kaur (Demo)",
            preferred_language="pa_gurmukhi",
            age=54,
            sex="F",
            phone_fake="00000-00001",
        )
        p2 = Patient(
            full_name="Bikram Singh (Demo)",
            preferred_language="pa_roman",
            age=61,
            sex="M",
            phone_fake="00000-00002",
        )
        p3 = Patient(
            full_name="Chanda Devi (Demo)",
            preferred_language="hi",
            age=48,
            sex="F",
            phone_fake="00000-00003",
        )
        db.add_all([p1, p2, p3])
        db.flush()

        u_p1 = User(
            username="patient1",
            password_hash=hash_password("patient123"),
            role="patient",
            patient_id=p1.id,
        )
        u_p2 = User(
            username="patient2",
            password_hash=hash_password("patient123"),
            role="patient",
            patient_id=p2.id,
        )
        u_p3 = User(
            username="patient3",
            password_hash=hash_password("patient123"),
            role="patient",
            patient_id=p3.id,
        )
        db.add_all([u_p1, u_p2, u_p3])
        db.flush()

        now = datetime.now(timezone.utc)

        # Visit 1: Gurmukhi patient — Diabetes + BP, empty_stomach + after_food meds, normal_variation + repeat labs
        v1 = Visit(
            patient_id=p1.id,
            visit_date=date(2026, 12, 20),
            chief_complaint="Routine diabetes and blood pressure follow-up",
            follow_up_date=date(2027, 1, 20),
            verification_status="verified",
            verified_by=staff.id,
            verified_at=now,
            created_by=staff.id,
        )
        db.add(v1)
        db.flush()
        db.add_all(
            [
                Diagnosis(visit_id=v1.id, name="Type 2 Diabetes Mellitus", notes="Stable on oral therapy"),
                Diagnosis(visit_id=v1.id, name="Essential Hypertension", notes="BP 132/84 mmHg"),
                Medication(
                    visit_id=v1.id,
                    name="Levothyroxine",
                    dose="50 mcg",
                    timing="Morning",
                    food_relation="empty_stomach",
                    duration="30 days",
                ),
                Medication(
                    visit_id=v1.id,
                    name="Metformin",
                    dose="500 mg",
                    timing="Morning and Night",
                    food_relation="after_food",
                    duration="30 days",
                ),
                TestInstruction(
                    visit_id=v1.id,
                    test_name="Fasting Blood Sugar",
                    instruction_text="Do not eat or drink anything except water for 8-10 hours before the test.",
                ),
                LabResult(
                    visit_id=v1.id,
                    test_name="HbA1c",
                    value=6.8,
                    unit="%",
                    ref_range_low=4.0,
                    ref_range_high=6.4,
                    doctor_flag="normal_variation",
                    recorded_by=staff.id,
                    verified_by=staff.id,
                    verified_at=now,
                ),
                LabResult(
                    visit_id=v1.id,
                    test_name="Fasting Blood Sugar",
                    value=138.0,
                    unit="mg/dL",
                    ref_range_low=70.0,
                    ref_range_high=100.0,
                    doctor_flag="repeat",
                    recorded_by=staff.id,
                    verified_by=staff.id,
                    verified_at=now,
                ),
            ]
        )

        # Visit 2: Roman Punjabi patient — Diabetes + BP, action + unreviewed labs
        v2 = Visit(
            patient_id=p2.id,
            visit_date=date(2026, 12, 22),
            chief_complaint="High blood sugar reading at home",
            follow_up_date=date(2027, 1, 5),
            verification_status="verified",
            verified_by=staff.id,
            verified_at=now,
            created_by=staff.id,
        )
        db.add(v2)
        db.flush()
        db.add_all(
            [
                Diagnosis(visit_id=v2.id, name="Type 2 Diabetes Mellitus", notes="Needs review"),
                Medication(
                    visit_id=v2.id,
                    name="Amlodipine",
                    dose="5 mg",
                    timing="Morning",
                    food_relation="after_food",
                    duration="30 days",
                ),
                LabResult(
                    visit_id=v2.id,
                    test_name="HbA1c",
                    value=9.4,
                    unit="%",
                    ref_range_low=4.0,
                    ref_range_high=6.4,
                    doctor_flag="action",
                    recorded_by=staff.id,
                    verified_by=staff.id,
                    verified_at=now,
                ),
                LabResult(
                    visit_id=v2.id,
                    test_name="Serum Creatinine",
                    value=1.5,
                    unit="mg/dL",
                    ref_range_low=0.7,
                    ref_range_high=1.2,
                    doctor_flag="unreviewed",
                    recorded_by=staff.id,
                    verified_by=staff.id,
                    verified_at=now,
                ),
            ]
        )

        # Visit 3: Hindi patient — BP + Diabetes, intentionally missing follow_up_date & duration
        v3 = Visit(
            patient_id=p3.id,
            visit_date=date(2026, 12, 24),
            chief_complaint="Blood pressure check",
            follow_up_date=None,  # Missing info case
            verification_status="verified",
            verified_by=staff.id,
            verified_at=now,
            created_by=staff.id,
        )
        db.add(v3)
        db.flush()
        db.add_all(
            [
                Diagnosis(visit_id=v3.id, name="Hypertension and Type 2 Diabetes", notes=""),
                Medication(
                    visit_id=v3.id,
                    name="Telmisartan",
                    dose="40 mg",
                    timing="Morning",
                    food_relation="empty_stomach",
                    duration=None,  # Missing duration case
                ),
                LabResult(
                    visit_id=v3.id,
                    test_name="Post-Prandial Blood Sugar",
                    value=195.0,
                    unit="mg/dL",
                    ref_range_low=None,  # Missing reference range case
                    ref_range_high=None,
                    doctor_flag="unreviewed",
                    recorded_by=staff.id,
                    verified_by=staff.id,
                    verified_at=now,
                ),
            ]
        )

        db.commit()
        print("Seeded 1 staff, 1 doctor, and 3 fake patients successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    seed_database()

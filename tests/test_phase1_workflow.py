from io import BytesIO
import json
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.models import AuditLog, Diagnosis, LabResult, Medication, PrescriptionPhoto, User, Visit
from app.services.extractor import FakePrescriptionExtractor, get_extractor
from tests.conftest import extract_csrf, login_as

VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def test_photo_upload_staging_and_confirm_workflow(
    client: TestClient, db_session: Session, seeded_users: dict[str, User], test_upload_dir
) -> None:
    """Extracted data stays in raw_extraction_json until staff press Confirm; photos are private."""
    login_as(client, "staff_test")
    dash = client.get("/staff")
    csrf = extract_csrf(dash.text)

    # Create visit
    resp = client.post(
        "/staff/visits",
        data={
            "patient_id": seeded_users["patient_a"].patient_id,
            "visit_date": "2026-12-26",
            "chief_complaint": "Checkup",
            "csrf_token": csrf,
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    visit_id = int(resp.headers["location"].split("/")[3])

    # Upload valid PNG
    verify_page = client.get(f"/staff/visits/{visit_id}/verify")
    csrf = extract_csrf(verify_page.text)
    upload_resp = client.post(
        f"/staff/visits/{visit_id}/upload",
        data={"csrf_token": csrf},
        files={"photo": ("parchi.png", BytesIO(VALID_PNG), "image/png")},
        follow_redirects=False,
    )
    assert upload_resp.status_code == 303

    # Verify photo stored with random filename, NOT original name
    photo = db_session.query(PrescriptionPhoto).filter(PrescriptionPhoto.visit_id == visit_id).first()
    assert photo is not None
    assert photo.file_path != "parchi.png"
    assert photo.file_path.endswith(".png")
    assert photo.raw_extraction_json is not None
    assert (test_upload_dir / photo.file_path).is_file()

    # Clinical rows MUST NOT exist before staff clicks Confirm
    assert db_session.query(Diagnosis).filter(Diagnosis.visit_id == visit_id).count() == 0
    assert db_session.query(Medication).filter(Medication.visit_id == visit_id).count() == 0

    # Staff can view photo; public/unauthenticated and patients cannot
    assert client.get(f"/photos/{photo.id}").status_code == 200
    assert client.get(f"/uploads/{photo.file_path}").status_code == 404

    # Confirm verification
    verify_page = client.get(f"/staff/visits/{visit_id}/verify")
    assert "Metformin" in verify_page.text
    csrf = extract_csrf(verify_page.text)
    confirm_resp = client.post(
        f"/staff/visits/{visit_id}/confirm",
        data={
            "csrf_token": csrf,
            "chief_complaint": "Diabetes checkup",
            "follow_up_date": "2027-01-10",
            "diag_name": "Type 2 Diabetes",
            "diag_notes": "Verified",
            "med_name": "Metformin",
            "med_dose": "500 mg",
            "med_timing": "BD",
            "med_food_relation": "after_food",
            "med_duration": "30 days",
            "inst_test_name": "FBS",
            "inst_text": "8 hours fasting",
        },
        follow_redirects=False,
    )
    assert confirm_resp.status_code == 303

    db_session.expire_all()
    visit = db_session.query(Visit).filter(Visit.id == visit_id).first()
    assert visit.verification_status == "verified"
    assert visit.verified_by == seeded_users["staff"].id
    assert db_session.query(Diagnosis).filter(Diagnosis.visit_id == visit_id).count() == 1
    assert db_session.query(Medication).filter(Medication.visit_id == visit_id).count() == 1

    # Post-verification edit by staff logs old/new and resets status to pending_verification
    verify_page = client.get(f"/staff/visits/{visit_id}/verify")
    csrf = extract_csrf(verify_page.text)
    client.post(
        f"/staff/visits/{visit_id}/confirm",
        data={
            "csrf_token": csrf,
            "chief_complaint": "Updated complaint",
            "follow_up_date": "2027-01-15",
            "diag_name": "Type 2 Diabetes",
            "diag_notes": "Updated",
            "med_name": "Metformin",
            "med_dose": "1000 mg",
            "med_timing": "OD",
            "med_food_relation": "after_food",
            "med_duration": "30 days",
            "inst_test_name": "FBS",
            "inst_text": "8 hours fasting",
        },
        follow_redirects=False,
    )
    db_session.expire_all()
    visit = db_session.query(Visit).filter(Visit.id == visit_id).first()
    assert visit.verification_status == "pending_verification"
    audit = (
        db_session.query(AuditLog)
        .filter(AuditLog.action == "visit_edited_post_verification")
        .first()
    )
    assert audit is not None
    details = json.loads(audit.details_json)
    assert details["old"]["medications"][0]["dose"] == "500 mg"
    assert details["new"]["medications"][0]["dose"] == "1000 mg"

    # Patient cannot view photo
    login_as(client, "patient_a")
    assert client.get(f"/photos/{photo.id}").status_code == 403


def test_photo_validation_rejects_bad_type_and_oversize(
    client: TestClient, db_session: Session, seeded_users: dict[str, User]
) -> None:
    login_as(client, "staff_test")
    dash = client.get("/staff")
    csrf = extract_csrf(dash.text)
    resp = client.post(
        "/staff/visits",
        data={"patient_id": seeded_users["patient_a"].patient_id, "visit_date": "2026-12-26", "csrf_token": csrf},
        follow_redirects=False,
    )
    visit_id = int(resp.headers["location"].split("/")[3])

    verify_page = client.get(f"/staff/visits/{visit_id}/verify")
    csrf = extract_csrf(verify_page.text)

    # Wrong extension / content
    bad_ext = client.post(
        f"/staff/visits/{visit_id}/upload",
        data={"csrf_token": csrf},
        files={"photo": ("malware.exe", BytesIO(b"MZ123"), "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Fake PNG magic bytes
    bad_magic = client.post(
        f"/staff/visits/{visit_id}/upload",
        data={"csrf_token": csrf},
        files={"photo": ("fake.png", BytesIO(b"not-a-png"), "image/png")},
    )
    assert bad_magic.status_code == 400

    # Oversize > 5MB
    oversize = client.post(
        f"/staff/visits/{visit_id}/upload",
        data={"csrf_token": csrf},
        files={"photo": ("big.png", BytesIO(VALID_PNG + b"\x00" * (5 * 1024 * 1024)), "image/png")},
    )
    assert oversize.status_code == 400


def test_manual_entry_works_when_extraction_fails(
    client: TestClient, db_session: Session, seeded_users: dict[str, User]
) -> None:
    app.dependency_overrides[get_extractor] = lambda: FakePrescriptionExtractor(fail=True)
    login_as(client, "staff_test")
    dash = client.get("/staff")
    csrf = extract_csrf(dash.text)
    resp = client.post(
        "/staff/visits",
        data={"patient_id": seeded_users["patient_a"].patient_id, "visit_date": "2026-12-26", "csrf_token": csrf},
        follow_redirects=False,
    )
    visit_id = int(resp.headers["location"].split("/")[3])

    verify_page = client.get(f"/staff/visits/{visit_id}/verify")
    csrf = extract_csrf(verify_page.text)
    client.post(
        f"/staff/visits/{visit_id}/upload",
        data={"csrf_token": csrf},
        files={"photo": ("parchi.png", BytesIO(VALID_PNG), "image/png")},
        follow_redirects=False,
    )

    verify_page = client.get(f"/staff/visits/{visit_id}/verify")
    assert "Simulated extraction failure" in verify_page.text
    csrf = extract_csrf(verify_page.text)

    # Staff can still enter manually and confirm
    confirm_resp = client.post(
        f"/staff/visits/{visit_id}/confirm",
        data={
            "csrf_token": csrf,
            "chief_complaint": "Manual entry",
            "follow_up_date": "2027-01-20",
            "diag_name": "Hypertension",
            "diag_notes": "Manual",
            "med_name": "Amlodipine",
            "med_dose": "5 mg",
            "med_timing": "OD",
            "med_food_relation": "after_food",
            "med_duration": "30 days",
            "inst_test_name": "",
            "inst_text": "",
        },
        follow_redirects=False,
    )
    assert confirm_resp.status_code == 303
    visit = db_session.query(Visit).filter(Visit.id == visit_id).first()
    assert visit.verification_status == "verified"


def test_lab_confirm_and_staff_cannot_set_doctor_flag(
    client: TestClient, db_session: Session, seeded_users: dict[str, User]
) -> None:
    login_as(client, "staff_test")
    dash = client.get("/staff")
    csrf = extract_csrf(dash.text)
    resp = client.post(
        "/staff/visits",
        data={"patient_id": seeded_users["patient_a"].patient_id, "visit_date": "2026-12-26", "csrf_token": csrf},
        follow_redirects=False,
    )
    visit_id = int(resp.headers["location"].split("/")[3])

    labs_page = client.get(f"/staff/visits/{visit_id}/labs")
    csrf = extract_csrf(labs_page.text)

    # Staff attempting to set doctor_flag must be rejected with 403
    forbidden = client.post(
        f"/staff/visits/{visit_id}/labs",
        data={
            "csrf_token": csrf,
            "test_name": "HbA1c",
            "value": "7.1",
            "unit": "%",
            "doctor_flag": "normal_variation",
        },
    )
    assert forbidden.status_code == 403

    # Normal staff lab entry defaults to unreviewed and requires confirm
    ok = client.post(
        f"/staff/visits/{visit_id}/labs",
        data={"csrf_token": csrf, "test_name": "HbA1c", "value": "7.1", "unit": "%"},
        follow_redirects=False,
    )
    assert ok.status_code == 303

    lab = db_session.query(LabResult).filter(LabResult.visit_id == visit_id).first()
    assert lab.doctor_flag == "unreviewed"
    assert lab.verified_at is None

    labs_page = client.get(f"/staff/visits/{visit_id}/labs")
    csrf = extract_csrf(labs_page.text)
    client.post(f"/staff/labs/{lab.id}/confirm", data={"csrf_token": csrf}, follow_redirects=False)
    db_session.expire_all()
    lab = db_session.query(LabResult).filter(LabResult.id == lab.id).first()
    assert lab.verified_by == seeded_users["staff"].id
    assert lab.verified_at is not None

    # Doctor can set doctor_flag
    login_as(client, "doctor_test")
    doc_page = client.get(f"/doctor/visits/{visit_id}")
    csrf = extract_csrf(doc_page.text)
    flag_resp = client.post(
        f"/doctor/labs/{lab.id}/flag",
        data={"csrf_token": csrf, "doctor_flag": "repeat"},
        follow_redirects=False,
    )
    assert flag_resp.status_code == 303
    db_session.expire_all()
    lab = db_session.query(LabResult).filter(LabResult.id == lab.id).first()
    assert lab.doctor_flag == "repeat"

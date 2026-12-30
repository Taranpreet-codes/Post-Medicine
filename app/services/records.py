from datetime import date, datetime, timezone
import json
from pathlib import Path
import uuid
from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.models import (
    Diagnosis,
    LabResult,
    Medication,
    Patient,
    PrescriptionPhoto,
    TestInstruction,
    User,
    Visit,
)
from app.services.audit import log_audit
from app.services.extractor import PrescriptionExtractor

MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_EXTENSIONS = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
ALLOWED_DOCTOR_FLAGS = {"unreviewed", "normal_variation", "repeat", "action"}


def get_patient_for_user(db: Session, user: User) -> Patient | None:
    """Return only the Patient record belonging to the authenticated patient user."""
    if user.role != "patient" or user.patient_id is None:
        return None
    return db.query(Patient).filter(Patient.id == user.patient_id).first()


def _detect_image_type(data: bytes, ext: str) -> str | None:
    """Verify file magic bytes match JPEG or PNG."""
    if ext in {".jpg", ".jpeg"} and data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if ext == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return None


async def save_and_extract_photo(
    db: Session,
    visit: Visit,
    file: UploadFile,
    actor: User,
    upload_dir: Path,
    extractor: PrescriptionExtractor,
) -> PrescriptionPhoto:
    """Validate, store with a random filename, and run extraction into raw_extraction_json."""
    filename = file.filename or ""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only JPG and PNG prescription photos are allowed.",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Photo exceeds maximum allowed size of 5 MB.",
        )

    detected_mime = _detect_image_type(data, ext)
    if not detected_mime:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File contents do not match a valid JPG or PNG image.",
        )

    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ext}"
    dest_path = upload_dir / stored_name
    dest_path.write_bytes(data)

    result = extractor.extract(dest_path, detected_mime)
    photo = PrescriptionPhoto(
        visit_id=visit.id,
        file_path=stored_name,
        content_type=detected_mime,
        file_size=len(data),
        raw_extraction_json=json.dumps(result.extracted, ensure_ascii=False) if result.extracted else None,
        unclear_fields_json=json.dumps(result.unclear_fields, ensure_ascii=False) if result.unclear_fields else None,
        extraction_error=result.error,
        uploaded_by=actor.id,
    )
    db.add(photo)
    db.flush()
    log_audit(
        db,
        actor,
        action="photo_uploaded",
        entity_type="prescription_photo",
        entity_id=photo.id,
        details={"visit_id": visit.id, "file_size": len(data), "extraction_error": result.error},
    )
    db.commit()
    db.refresh(photo)
    return photo


def _snapshot_visit(visit: Visit) -> dict:
    """Capture current clinical fields of a visit for old/new audit diffs."""
    return {
        "chief_complaint": visit.chief_complaint,
        "follow_up_date": visit.follow_up_date.isoformat() if visit.follow_up_date else None,
        "verification_status": visit.verification_status,
        "diagnoses": [{"name": d.name, "notes": d.notes} for d in visit.diagnoses],
        "medications": [
            {
                "name": m.name,
                "dose": m.dose,
                "timing": m.timing,
                "food_relation": m.food_relation,
                "duration": m.duration,
                "missed_dose_instruction": m.missed_dose_instruction,
                "food_drink_interaction": m.food_drink_interaction,
                "storage_instruction": m.storage_instruction,
                "fasting_day_instruction": m.fasting_day_instruction,
            }
            for m in visit.medications
        ],
        "test_instructions": [
            {"test_name": t.test_name, "instruction_text": t.instruction_text}
            for t in visit.test_instructions
        ],
    }


def _replace_visit_clinical_rows(
    db: Session,
    visit: Visit,
    chief_complaint: str | None,
    follow_up_date: date | None,
    diagnoses_data: list[dict],
    medications_data: list[dict],
    instructions_data: list[dict],
) -> None:
    visit.chief_complaint = chief_complaint or None
    visit.follow_up_date = follow_up_date

    visit.diagnoses.clear()
    visit.medications.clear()
    visit.test_instructions.clear()
    db.flush()

    for d in diagnoses_data:
        if d.get("name", "").strip():
            visit.diagnoses.append(Diagnosis(name=d["name"].strip(), notes=d.get("notes") or None))

    for m in medications_data:
        if m.get("name", "").strip():
            visit.medications.append(
                Medication(
                    name=m["name"].strip(),
                    dose=(m.get("dose") or "").strip(),
                    timing=(m.get("timing") or "").strip(),
                    food_relation=(m.get("food_relation") or "unspecified").strip(),
                    duration=(m.get("duration") or "").strip() or None,
                    missed_dose_instruction=(m.get("missed_dose_instruction") or "").strip() or None,
                    food_drink_interaction=(m.get("food_drink_interaction") or "").strip() or None,
                    storage_instruction=(m.get("storage_instruction") or "").strip() or None,
                    fasting_day_instruction=(m.get("fasting_day_instruction") or "").strip() or None,
                )
            )

    for t in instructions_data:
        if t.get("test_name", "").strip() and t.get("instruction_text", "").strip():
            visit.test_instructions.append(
                TestInstruction(
                    test_name=t["test_name"].strip(),
                    instruction_text=t["instruction_text"].strip(),
                )
            )


def confirm_visit_verification(
    db: Session,
    visit: Visit,
    actor: User,
    chief_complaint: str | None,
    follow_up_date: date | None,
    diagnoses_data: list[dict],
    medications_data: list[dict],
    instructions_data: list[dict],
) -> Visit:
    """Create clinical rows from staff-checked form and mark visit verified."""
    _replace_visit_clinical_rows(
        db, visit, chief_complaint, follow_up_date, diagnoses_data, medications_data, instructions_data
    )
    visit.verification_status = "verified"
    visit.verified_by = actor.id
    visit.verified_at = datetime.now(timezone.utc)
    db.flush()
    log_audit(
        db,
        actor,
        action="visit_verified",
        entity_type="visit",
        entity_id=visit.id,
        details={"new": _snapshot_visit(visit)},
    )
    db.commit()
    db.refresh(visit)
    return visit


def edit_visit_records(
    db: Session,
    visit: Visit,
    actor: User,
    chief_complaint: str | None,
    follow_up_date: date | None,
    diagnoses_data: list[dict],
    medications_data: list[dict],
    instructions_data: list[dict],
) -> Visit:
    """Edit visit records; post-verification edits log old/new and staff edits reset to pending."""
    was_verified = visit.verification_status == "verified"
    old_snapshot = _snapshot_visit(visit)

    _replace_visit_clinical_rows(
        db, visit, chief_complaint, follow_up_date, diagnoses_data, medications_data, instructions_data
    )

    if was_verified and actor.role == "staff":
        visit.verification_status = "pending_verification"
        visit.verified_by = None
        visit.verified_at = None

    db.flush()
    new_snapshot = _snapshot_visit(visit)
    if was_verified:
        for s in visit.summaries:
            if s.status == "approved":
                s.status = "draft"
                s.approved_by = None
                s.approved_at = None
        log_audit(
            db,
            actor,
            action="visit_edited_post_verification",
            entity_type="visit",
            entity_id=visit.id,
            details={"old": old_snapshot, "new": new_snapshot},
        )
    else:
        log_audit(
            db,
            actor,
            action="visit_edited",
            entity_type="visit",
            entity_id=visit.id,
            details={"old": old_snapshot, "new": new_snapshot},
        )
    db.commit()
    db.refresh(visit)
    return visit


def add_lab_result(
    db: Session,
    visit: Visit,
    actor: User,
    test_name: str,
    value: float,
    unit: str,
    ref_range_low: float | None,
    ref_range_high: float | None,
    requested_doctor_flag: str | None = None,
) -> LabResult:
    """Add a lab result. Staff can never set doctor_flag."""
    if actor.role == "staff" and requested_doctor_flag not in (None, "", "unreviewed"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff cannot set doctor_flag on lab results.",
        )

    flag = "unreviewed"
    if actor.role == "doctor" and requested_doctor_flag in ALLOWED_DOCTOR_FLAGS:
        flag = requested_doctor_flag

    lab = LabResult(
        visit_id=visit.id,
        test_name=test_name.strip(),
        value=value,
        unit=unit.strip(),
        ref_range_low=ref_range_low,
        ref_range_high=ref_range_high,
        doctor_flag=flag,
        recorded_by=actor.id,
    )
    db.add(lab)
    db.flush()
    log_audit(
        db,
        actor,
        action="lab_added",
        entity_type="lab_result",
        entity_id=lab.id,
        details={"visit_id": visit.id, "test_name": lab.test_name, "value": lab.value, "unit": lab.unit},
    )
    db.commit()
    db.refresh(lab)
    return lab


def confirm_lab_result(db: Session, lab: LabResult, actor: User) -> LabResult:
    """Confirm/verify an entered lab result."""
    lab.verified_by = actor.id
    lab.verified_at = datetime.now(timezone.utc)
    db.flush()
    log_audit(
        db,
        actor,
        action="lab_verified",
        entity_type="lab_result",
        entity_id=lab.id,
        details={"visit_id": lab.visit_id, "test_name": lab.test_name},
    )
    db.commit()
    db.refresh(lab)
    return lab


def set_lab_doctor_flag(db: Session, lab: LabResult, actor: User, doctor_flag: str) -> LabResult:
    """Doctor-only action to set doctor_flag on a lab result."""
    if actor.role != "doctor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a doctor can set doctor_flag.",
        )
    if doctor_flag not in ALLOWED_DOCTOR_FLAGS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid doctor_flag.")

    old_flag = lab.doctor_flag
    lab.doctor_flag = doctor_flag
    db.flush()
    log_audit(
        db,
        actor,
        action="lab_flag_updated",
        entity_type="lab_result",
        entity_id=lab.id,
        details={"old": {"doctor_flag": old_flag}, "new": {"doctor_flag": doctor_flag}},
    )
    db.commit()
    db.refresh(lab)
    return lab

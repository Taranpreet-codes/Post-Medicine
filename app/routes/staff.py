from datetime import date
import json
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import LabResult, Patient, PrescriptionPhoto, User, Visit
from app.security import get_csrf_token, require_role, verify_csrf_token
from app.services.audit import log_audit
from app.services.extractor import PrescriptionExtractor, get_extractor
from app.services.records import (
    add_lab_result,
    confirm_lab_result,
    confirm_visit_verification,
    edit_visit_records,
    save_and_extract_photo,
)
from app.templating import UPLOAD_DIR, templates

router = APIRouter(prefix="/staff", tags=["staff"])


def _parse_date(value: str | None) -> date | None:
    if not value or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid date format.") from exc


def _parse_float(value: str | None) -> float | None:
    if value is None or not value.strip():
        return None
    try:
        return float(value.strip())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid numeric value.") from exc


@router.get("", response_class=HTMLResponse)
def staff_dashboard(
    request: Request,
    user: User = Depends(require_role("staff")),
    db: Session = Depends(get_db),
):
    patients = db.query(Patient).order_by(Patient.id).all()
    visits = db.query(Visit).order_by(Visit.id.desc()).all()
    return templates.TemplateResponse(
        request,
        "staff_dashboard.html",
        {
            "user": user,
            "patients": patients,
            "visits": visits,
            "today": date.today().isoformat(),
            "csrf_token": get_csrf_token(request),
        },
    )


@router.post("/visits")
def create_visit(
    patient_id: int = Form(...),
    visit_date: str = Form(...),
    chief_complaint: str = Form(""),
    _: None = Depends(verify_csrf_token),
    user: User = Depends(require_role("staff")),
    db: Session = Depends(get_db),
):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")

    visit = Visit(
        patient_id=patient.id,
        visit_date=_parse_date(visit_date) or date.today(),
        chief_complaint=chief_complaint.strip() or None,
        verification_status="pending_verification",
        created_by=user.id,
    )
    db.add(visit)
    db.flush()
    log_audit(
        db,
        user,
        action="visit_created",
        entity_type="visit",
        entity_id=visit.id,
        details={"patient_id": patient.id},
    )
    db.commit()
    return RedirectResponse(url=f"/staff/visits/{visit.id}/verify", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/visits/{visit_id}/verify", response_class=HTMLResponse)
def verify_visit_page(
    visit_id: int,
    request: Request,
    user: User = Depends(require_role("staff")),
    db: Session = Depends(get_db),
):
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit not found.")

    latest_photo = (
        db.query(PrescriptionPhoto)
        .filter(PrescriptionPhoto.visit_id == visit_id)
        .order_by(PrescriptionPhoto.id.desc())
        .first()
    )
    unclear_fields: list[str] = []
    form_data: dict = {
        "chief_complaint": visit.chief_complaint or "",
        "follow_up_date": visit.follow_up_date.isoformat() if visit.follow_up_date else "",
        "diagnoses": [{"name": d.name, "notes": d.notes or ""} for d in visit.diagnoses],
        "medications": [
            {
                "name": m.name,
                "dose": m.dose,
                "timing": m.timing,
                "food_relation": m.food_relation,
                "duration": m.duration or "",
                "missed_dose_instruction": m.missed_dose_instruction or "",
                "food_drink_interaction": m.food_drink_interaction or "",
                "storage_instruction": m.storage_instruction or "",
                "fasting_day_instruction": m.fasting_day_instruction or "",
            }
            for m in visit.medications
        ],
        "test_instructions": [
            {"test_name": t.test_name, "instruction_text": t.instruction_text}
            for t in visit.test_instructions
        ],
    }

    # Before confirmation, stage extracted values from raw_extraction_json without creating DB rows
    if visit.verification_status == "pending_verification" and latest_photo and latest_photo.raw_extraction_json:
        extracted = json.loads(latest_photo.raw_extraction_json)
        if not form_data["chief_complaint"] and extracted.get("chief_complaint"):
            form_data["chief_complaint"] = extracted["chief_complaint"]
        if not form_data["follow_up_date"] and extracted.get("follow_up_date"):
            form_data["follow_up_date"] = extracted["follow_up_date"]
        if not form_data["diagnoses"] and extracted.get("diagnoses"):
            form_data["diagnoses"] = extracted["diagnoses"]
        if not form_data["medications"] and extracted.get("medications"):
            form_data["medications"] = extracted["medications"]
        if not form_data["test_instructions"] and extracted.get("test_instructions"):
            form_data["test_instructions"] = extracted["test_instructions"]
        if latest_photo.unclear_fields_json:
            unclear_fields = json.loads(latest_photo.unclear_fields_json)

    # Ensure at least one blank row for manual entry
    if not form_data["diagnoses"]:
        form_data["diagnoses"] = [{"name": "", "notes": ""}]
    if not form_data["medications"]:
        form_data["medications"] = [
            {"name": "", "dose": "", "timing": "", "food_relation": "unspecified", "duration": ""}
        ]
    if not form_data["test_instructions"]:
        form_data["test_instructions"] = [{"test_name": "", "instruction_text": ""}]

    return templates.TemplateResponse(
        request,
        "staff_verify.html",
        {
            "user": user,
            "visit": visit,
            "latest_photo": latest_photo,
            "form_data": form_data,
            "unclear_fields": unclear_fields,
            "csrf_token": get_csrf_token(request),
        },
    )


@router.post("/visits/{visit_id}/upload")
async def upload_photo(
    visit_id: int,
    photo: UploadFile = File(...),
    _: None = Depends(verify_csrf_token),
    user: User = Depends(require_role("staff")),
    db: Session = Depends(get_db),
    extractor: PrescriptionExtractor = Depends(get_extractor),
):
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit not found.")
    await save_and_extract_photo(db, visit, photo, user, UPLOAD_DIR, extractor)
    return RedirectResponse(url=f"/staff/visits/{visit.id}/verify", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/visits/{visit_id}/confirm")
async def confirm_or_edit_visit(
    visit_id: int,
    request: Request,
    _: None = Depends(verify_csrf_token),
    user: User = Depends(require_role("staff")),
    db: Session = Depends(get_db),
):
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit not found.")

    form = await request.form()
    chief_complaint = str(form.get("chief_complaint") or "").strip() or None
    follow_up_date = _parse_date(str(form.get("follow_up_date") or ""))

    diag_names = form.getlist("diag_name")
    diag_notes = form.getlist("diag_notes")
    diagnoses_data = [
        {"name": str(n), "notes": str(diag_notes[i]) if i < len(diag_notes) else ""}
        for i, n in enumerate(diag_names)
    ]

    med_names = form.getlist("med_name")
    med_doses = form.getlist("med_dose")
    med_timings = form.getlist("med_timing")
    med_foods = form.getlist("med_food_relation")
    med_durations = form.getlist("med_duration")
    med_missed = form.getlist("med_missed_dose_instruction")
    med_food_drink = form.getlist("med_food_drink_interaction")
    med_storage = form.getlist("med_storage_instruction")
    med_fasting_day = form.getlist("med_fasting_day_instruction")
    medications_data = [
        {
            "name": str(n),
            "dose": str(med_doses[i]) if i < len(med_doses) else "",
            "timing": str(med_timings[i]) if i < len(med_timings) else "",
            "food_relation": str(med_foods[i]) if i < len(med_foods) else "unspecified",
            "duration": str(med_durations[i]) if i < len(med_durations) else "",
            "missed_dose_instruction": str(med_missed[i]) if i < len(med_missed) else "",
            "food_drink_interaction": str(med_food_drink[i]) if i < len(med_food_drink) else "",
            "storage_instruction": str(med_storage[i]) if i < len(med_storage) else "",
            "fasting_day_instruction": str(med_fasting_day[i]) if i < len(med_fasting_day) else "",
        }
        for i, n in enumerate(med_names)
    ]

    inst_names = form.getlist("inst_test_name")
    inst_texts = form.getlist("inst_text")
    instructions_data = [
        {
            "test_name": str(n),
            "instruction_text": str(inst_texts[i]) if i < len(inst_texts) else "",
        }
        for i, n in enumerate(inst_names)
    ]

    if visit.verification_status == "pending_verification":
        confirm_visit_verification(
            db,
            visit,
            user,
            chief_complaint,
            follow_up_date,
            diagnoses_data,
            medications_data,
            instructions_data,
        )
    else:
        edit_visit_records(
            db,
            visit,
            user,
            chief_complaint,
            follow_up_date,
            diagnoses_data,
            medications_data,
            instructions_data,
        )

    return RedirectResponse(url=f"/staff/visits/{visit.id}/verify", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/visits/{visit_id}/labs", response_class=HTMLResponse)
def staff_labs_page(
    visit_id: int,
    request: Request,
    user: User = Depends(require_role("staff")),
    db: Session = Depends(get_db),
):
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit not found.")
    return templates.TemplateResponse(
        request,
        "staff_labs.html",
        {"user": user, "visit": visit, "csrf_token": get_csrf_token(request)},
    )


@router.post("/visits/{visit_id}/labs")
async def staff_add_lab(
    visit_id: int,
    request: Request,
    _: None = Depends(verify_csrf_token),
    user: User = Depends(require_role("staff")),
    db: Session = Depends(get_db),
):
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit not found.")
    form = await request.form()
    test_name = str(form.get("test_name") or "").strip()
    value = _parse_float(str(form.get("value") or ""))
    unit = str(form.get("unit") or "").strip()
    ref_low = _parse_float(str(form.get("ref_range_low") or ""))
    ref_high = _parse_float(str(form.get("ref_range_high") or ""))
    requested_flag = str(form.get("doctor_flag")) if "doctor_flag" in form else None

    if not test_name or value is None or not unit:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Test name, value, and unit are required.")

    add_lab_result(db, visit, user, test_name, value, unit, ref_low, ref_high, requested_flag)
    return RedirectResponse(url=f"/staff/visits/{visit.id}/labs", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/labs/{lab_id}/confirm")
def staff_confirm_lab(
    lab_id: int,
    _: None = Depends(verify_csrf_token),
    user: User = Depends(require_role("staff")),
    db: Session = Depends(get_db),
):
    lab = db.query(LabResult).filter(LabResult.id == lab_id).first()
    if not lab:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lab result not found.")
    confirm_lab_result(db, lab, user)
    return RedirectResponse(url=f"/staff/visits/{lab.visit_id}/labs", status_code=status.HTTP_303_SEE_OTHER)

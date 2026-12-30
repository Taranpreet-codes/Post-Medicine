from datetime import date
from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Escalation, LabResult, Summary, User, Visit
from app.security import get_csrf_token, require_role, verify_csrf_token
from app.services.chat import acknowledge_escalation
from app.services.records import edit_visit_records, set_lab_doctor_flag
from app.services.summaries import (
    SUPPORTED_LANGUAGES,
    SummaryWordsmith,
    draft_visit_summary,
    get_wordsmith,
    reject_summary,
    update_and_approve_summary,
)
from app.templating import templates

router = APIRouter(prefix="/doctor", tags=["doctor"])


def _parse_date(value: str | None) -> date | None:
    if not value or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid date format.") from exc


@router.get("", response_class=HTMLResponse)
def doctor_dashboard(
    request: Request,
    user: User = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    visits = db.query(Visit).order_by(Visit.id.desc()).all()
    escalations = db.query(Escalation).order_by(Escalation.status.desc(), Escalation.id.desc()).all()
    return templates.TemplateResponse(
        request,
        "doctor_dashboard.html",
        {
            "user": user,
            "visits": visits,
            "escalations": escalations,
            "csrf_token": get_csrf_token(request),
        },
    )


@router.post("/escalations/{escalation_id}/acknowledge")
def doctor_acknowledge_escalation(
    escalation_id: int,
    _: None = Depends(verify_csrf_token),
    user: User = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    esc = db.query(Escalation).filter(Escalation.id == escalation_id).first()
    if not esc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Escalation not found.")
    acknowledge_escalation(db, esc, user)
    return RedirectResponse(url="/doctor", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/visits/{visit_id}", response_class=HTMLResponse)
def doctor_visit_detail(
    visit_id: int,
    request: Request,
    user: User = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit not found.")
    return templates.TemplateResponse(
        request,
        "doctor_visit.html",
        {
            "user": user,
            "visit": visit,
            "supported_languages": SUPPORTED_LANGUAGES,
            "csrf_token": get_csrf_token(request),
        },
    )


@router.post("/visits/{visit_id}/edit")
async def doctor_edit_visit(
    visit_id: int,
    request: Request,
    _: None = Depends(verify_csrf_token),
    user: User = Depends(require_role("doctor")),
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
    return RedirectResponse(url=f"/doctor/visits/{visit.id}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/labs/{lab_id}/flag")
def doctor_flag_lab(
    lab_id: int,
    doctor_flag: str = Form(...),
    _: None = Depends(verify_csrf_token),
    user: User = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    lab = db.query(LabResult).filter(LabResult.id == lab_id).first()
    if not lab:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lab result not found.")
    set_lab_doctor_flag(db, lab, user, doctor_flag)
    return RedirectResponse(url=f"/doctor/visits/{lab.visit_id}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/visits/{visit_id}/summaries/draft")
def doctor_draft_summary(
    visit_id: int,
    language: str = Form(...),
    _: None = Depends(verify_csrf_token),
    user: User = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
    wordsmith: SummaryWordsmith = Depends(get_wordsmith),
):
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit not found.")
    draft_visit_summary(db, visit, language, user, wordsmith)
    return RedirectResponse(url=f"/doctor/visits/{visit.id}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/summaries/{summary_id}/save")
def doctor_save_or_approve_summary(
    summary_id: int,
    main_problems_text: str = Form(...),
    medicines_text: str = Form(...),
    precautions_text: str = Form(...),
    follow_up_text: str = Form(...),
    action: str = Form("save"),
    _: None = Depends(verify_csrf_token),
    user: User = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    summary = db.query(Summary).filter(Summary.id == summary_id).first()
    if not summary:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Summary not found.")
    update_and_approve_summary(
        db,
        summary,
        user,
        main_problems_text,
        medicines_text,
        precautions_text,
        follow_up_text,
        approve=(action == "approve"),
    )
    return RedirectResponse(url=f"/doctor/visits/{summary.visit_id}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/summaries/{summary_id}/reject")
def doctor_reject_summary(
    summary_id: int,
    reason: str = Form(""),
    _: None = Depends(verify_csrf_token),
    user: User = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    summary = db.query(Summary).filter(Summary.id == summary_id).first()
    if not summary:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Summary not found.")
    reject_summary(db, summary, user, reason)
    return RedirectResponse(url=f"/doctor/visits/{summary.visit_id}", status_code=status.HTTP_303_SEE_OTHER)

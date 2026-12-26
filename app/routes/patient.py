from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Escalation, Message, User
from app.security import get_csrf_token, require_role, verify_csrf_token
from app.services.chat import ChatWordsmith, get_chat_wordsmith, handle_patient_message
from app.services.labs import get_patient_lab_explanations, get_patient_test_instructions
from app.services.records import get_patient_for_user
from app.services.summaries import get_approved_summary_for_patient
from app.templating import templates

router = APIRouter(prefix="/patient", tags=["patient"])


@router.get("", response_class=HTMLResponse)
def patient_home(
    request: Request,
    user: User = Depends(require_role("patient")),
    db: Session = Depends(get_db),
):
    """Show doctor-approved summary, lab explanations, test instructions, and web chat."""
    patient = get_patient_for_user(db, user)
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found.")

    approved_summary = get_approved_summary_for_patient(db, patient.id, patient.preferred_language)
    explained_labs = get_patient_lab_explanations(db, patient.id, patient.preferred_language)
    test_instructions = get_patient_test_instructions(db, patient.id)
    messages = (
        db.query(Message)
        .filter(Message.patient_id == patient.id)
        .order_by(Message.id.asc())
        .all()
    )
    escalations = (
        db.query(Escalation)
        .filter(Escalation.patient_id == patient.id)
        .order_by(Escalation.id.desc())
        .all()
    )

    return templates.TemplateResponse(
        request,
        "patient_home.html",
        {
            "user": user,
            "patient_name": patient.full_name,
            "approved_summary": approved_summary,
            "explained_labs": explained_labs,
            "test_instructions": test_instructions,
            "messages": messages,
            "escalations": escalations,
            "csrf_token": get_csrf_token(request),
        },
    )


@router.post("/chat")
def patient_chat_submit(
    question: str = Form(...),
    _: None = Depends(verify_csrf_token),
    user: User = Depends(require_role("patient")),
    db: Session = Depends(get_db),
    wordsmith: ChatWordsmith = Depends(get_chat_wordsmith),
):
    """Handle a web chat message from the authenticated patient."""
    patient = get_patient_for_user(db, user)
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found.")
    if not question.strip():
        return RedirectResponse(url="/patient", status_code=status.HTTP_303_SEE_OTHER)

    handle_patient_message(db, patient.id, question.strip(), wordsmith)
    return RedirectResponse(url="/patient", status_code=status.HTTP_303_SEE_OTHER)

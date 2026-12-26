from datetime import datetime, timezone
import json
from typing import Protocol
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Summary, User, Visit
from app.services.audit import log_audit

SUPPORTED_LANGUAGES = ("pa_gurmukhi", "pa_roman", "hi", "en")

LANG_STRINGS: dict[str, dict] = {
    "pa_gurmukhi": {
        "problems_hdr": "ਮੁੱਖ ਸਮੱਸਿਆਵਾਂ",
        "meds_hdr": "ਦਵਾਈਆਂ ਅਤੇ ਲੈਣ ਦਾ ਤਰੀਕਾ",
        "precautions_hdr": "ਸਾਵਧਾਨੀਆਂ",
        "followup_hdr": "ਅਗਲੀ ਮੁਲਾਕਾਤ",
        "missing_info": "ਜਾਣਕਾਰੀ ਮੌਜੂਦ ਨਹੀਂ ਹੈ — ਕਿਰਪਾ ਕਰਕੇ ਕਲੀਨਿਕ ਨਾਲ ਪੁਸ਼ਟੀ ਕਰੋ।",
        "followup_prefix": "ਅਗਲੀ ਮੁਲਾਕਾਤ ਦੀ ਮਿਤੀ:",
        "food": {
            "empty_stomach": "ਖਾਲੀ ਪੇਟ",
            "after_food": "ਖਾਣੇ ਤੋਂ ਬਾਅਦ",
            "with_food": "ਖਾਣੇ ਦੇ ਨਾਲ",
            "before_food": "ਖਾਣੇ ਤੋਂ ਪਹਿਲਾਂ",
            "unspecified": "ਖਾਣੇ ਬਾਰੇ ਜਾਣਕਾਰੀ ਦਰਜ ਨਹੀਂ (ਕਲੀਨਿਕ ਤੋਂ ਪੁੱਛੋ)",
        },
        "disclosure": (
            "ਨੋਟ: ਇਹ ਇੱਕ AI ਸਹਾਇਕ ਹੈ ਜੋ ਤੁਹਾਡੇ ਡਾਕਟਰ ਵੱਲੋਂ ਮਨਜ਼ੂਰ ਕੀਤੀ ਜਾਣਕਾਰੀ ਸਮਝਾਉਂਦਾ ਹੈ। "
            "ਇਹ 24 ਘੰਟੇ ਨਿਗਰਾਨੀ ਹੇਠ ਨਹੀਂ ਹੈ। ਕਿਸੇ ਵੀ ਸਵਾਲ ਜਾਂ ਤਕਲੀਫ਼ ਲਈ ਕਲੀਨਿਕ ਦੇ ਸਟਾਫ਼ ਜਾਂ ਡਾਕਟਰ ਨਾਲ ਸੰਪਰਕ ਕਰੋ।"
        ),
        "no_meds": "ਕੋਈ ਦਵਾਈ ਦਰਜ ਨਹੀਂ ਹੈ — ਕਿਰਪਾ ਕਰਕੇ ਕਲੀਨਿਕ ਨਾਲ ਪੁਸ਼ਟੀ ਕਰੋ।",
        "no_diag": "ਤਸ਼ਖ਼ੀਸ ਦਰਜ ਨਹੀਂ ਹੈ — ਕਿਰਪਾ ਕਰਕੇ ਕਲੀਨਿਕ ਨਾਲ ਪੁਸ਼ਟੀ ਕਰੋ।",
        "default_precautions": (
            "ਦਵਾਈਆਂ ਸਮੇਂ ਸਿਰ ਲਓ। ਆਪਣੀ ਮਰਜ਼ੀ ਨਾਲ ਕੋਈ ਦਵਾਈ ਬੰਦ ਨਾ ਕਰੋ ਜਾਂ ਖੁਰਾਕ ਨਾ ਬਦਲੋ। "
            "ਜੇ ਚੱਕਰ ਆਉਣ, ਬਹੁਤ ਪਸੀਨਾ ਆਵੇ, ਜਾਂ ਛਾਤੀ ਵਿੱਚ ਦਰਦ ਹੋਵੇ ਤਾਂ ਤੁਰੰਤ 112/108 'ਤੇ ਕਾਲ ਕਰੋ।"
        ),
    },
    "pa_roman": {
        "problems_hdr": "Mukhya Samasyaavan",
        "meds_hdr": "Dawaiyan ate lain da tareeka",
        "precautions_hdr": "Savdhaniyan",
        "followup_hdr": "Agli Mulaqat (Follow-up)",
        "missing_info": "Jaankari darj nahi hai — kirpa karke clinic naal pushti karo.",
        "followup_prefix": "Agli mulaqat di tareekh:",
        "food": {
            "empty_stomach": "Khaali pet",
            "after_food": "Khaane ton baad",
            "with_food": "Khaane de naal",
            "before_food": "Khaane ton pehlan",
            "unspecified": "Khaane baare jaankari darj nahi (clinic ton puchho)",
        },
        "disclosure": (
            "Note: Eh ik AI sahayak hai jo tuhade doctor wallon manzoor kiti jaankari samjhaunda hai. "
            "Eh 24 ghante nigrani heth nahi hai. Kise vi sawaal ya takleef layi clinic de staff ya doctor naal sampark karo."
        ),
        "no_meds": "Koi dawai darj nahi hai — kirpa karke clinic naal pushti karo.",
        "no_diag": "Diagnosis darj nahi hai — kirpa karke clinic naal pushti karo.",
        "default_precautions": (
            "Dawaiyan samay sir lao. Apni marzi naal koi dawai band na karo ya dose na badlo. "
            "Je chakkar aavan, bahut paseena aave, ya chhati vich dard hove taan turant 112/108 te call karo."
        ),
    },
    "hi": {
        "problems_hdr": "मुख्य समस्याएं",
        "meds_hdr": "दवाइयां और लेने का तरीका",
        "precautions_hdr": "सावधानियां",
        "followup_hdr": "अगली मुलाकात (फॉलो-अप)",
        "missing_info": "जानकारी उपलब्ध नहीं है — कृपया क्लिनिक से पुष्टि करें।",
        "followup_prefix": "अगली मुलाकात की तारीख:",
        "food": {
            "empty_stomach": "खाली पेट",
            "after_food": "खाने के बाद",
            "with_food": "खाने के साथ",
            "before_food": "खाने से पहले",
            "unspecified": "खाने के संबंध में जानकारी दर्ज नहीं (क्लिनिक से पूछें)",
        },
        "disclosure": (
            "नोट: यह एक AI सहायक है जो आपके डॉक्टर द्वारा स्वीकृत जानकारी को समझाता है। "
            "इसकी 24 घंटे निगरानी नहीं होती। किसी भी सवाल या परेशानी के लिए क्लिनिक के स्टाफ या डॉक्टर से संपर्क करें।"
        ),
        "no_meds": "कोई दवाई दर्ज नहीं है — कृपया क्लिनिक से पुष्टि करें।",
        "no_diag": "निदान दर्ज नहीं है — कृपया क्लिनिक से पुष्टि करें।",
        "default_precautions": (
            "दवाइयां समय पर लें। अपनी मर्जी से कोई दवाई बंद न करें या खुराक न बदलें। "
            "यदि चक्कर आएं, बहुत पसीना आए, या सीने में दर्द हो तो तुरंत 112/108 पर कॉल करें।"
        ),
    },
    "en": {
        "problems_hdr": "Main Problems",
        "meds_hdr": "Medicines and How to Take Them",
        "precautions_hdr": "Precautions",
        "followup_hdr": "Follow-up",
        "missing_info": "Information is missing — please confirm with the clinic.",
        "followup_prefix": "Next follow-up date:",
        "food": {
            "empty_stomach": "On an empty stomach",
            "after_food": "After food",
            "with_food": "With food",
            "before_food": "Before food",
            "unspecified": "Food timing not specified (please confirm with clinic)",
        },
        "disclosure": (
            "Note: This is an AI assistant explaining information approved by your doctor. "
            "Messages are not monitored around the clock. For any question or concern, please contact clinic staff or your doctor."
        ),
        "no_meds": "No medicines recorded — please confirm with the clinic.",
        "no_diag": "Diagnosis not recorded — please confirm with the clinic.",
        "default_precautions": (
            "Take your medicines on time. Do not start, stop, or change any dose on your own. "
            "If you feel dizzy, sweaty, or have chest pain, call 112 or 108 and go to the nearest emergency department."
        ),
    },
}


class SummaryWordsmith(Protocol):
    """Interface for wording plain-language main problems & precautions (never numbers/doses/dates)."""

    def draft_narrative(self, diagnoses: list[str], language: str) -> tuple[str, str]:
        """Return (main_problems_text, precautions_text)."""
        ...


class FakeSummaryWordsmith:
    """Offline deterministic wordsmith for tests and fallback."""

    def draft_narrative(self, diagnoses: list[str], language: str) -> tuple[str, str]:
        strings = LANG_STRINGS[language]
        if not diagnoses:
            problems = strings["no_diag"]
        else:
            problems = "\n".join(f"- {d}" for d in diagnoses)
        return problems, strings["default_precautions"]


class GeminiSummaryWordsmith:
    """Gemini wordsmith for narrative sections; falls back to FakeSummaryWordsmith on error."""

    def draft_narrative(self, diagnoses: list[str], language: str) -> tuple[str, str]:
        settings = get_settings()
        fallback = FakeSummaryWordsmith()
        if not settings.gemini_api_key or settings.gemini_api_key == "your-gemini-api-key-here":
            return fallback.draft_narrative(diagnoses, language)
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=settings.gemini_api_key)
            prompt = (
                f"Write short, everyday-word patient explanations in language={language} "
                f"for these doctor-recorded diagnoses: {json.dumps(diagnoses)}. "
                "Do NOT include any medicine names, doses, timings, or dates. "
                "Return JSON with keys: main_problems_text, precautions_text."
            )
            resp = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            data = json.loads(resp.text or "{}")
            mp = str(data.get("main_problems_text") or "").strip()
            pr = str(data.get("precautions_text") or "").strip()
            if not mp or not pr:
                return fallback.draft_narrative(diagnoses, language)
            return mp, pr
        except Exception:  # noqa: BLE001
            return fallback.draft_narrative(diagnoses, language)


def get_wordsmith() -> SummaryWordsmith:
    return GeminiSummaryWordsmith()


def build_medicines_fixed_slots(visit: Visit, language: str) -> str:
    """Build medicines section strictly from database rows into fixed slots."""
    strings = LANG_STRINGS[language]
    if not visit.medications:
        return strings["no_meds"]

    lines: list[str] = []
    for med in visit.medications:
        food_label = strings["food"].get(med.food_relation, strings["food"]["unspecified"])
        duration_label = med.duration if med.duration else strings["missing_info"]
        dose_label = med.dose if med.dose else strings["missing_info"]
        timing_label = med.timing if med.timing else strings["missing_info"]
        lines.append(
            f"- {med.name}: {dose_label} | {timing_label} | {food_label} | {duration_label}"
        )
    return "\n".join(lines)


def build_follow_up_fixed_slot(visit: Visit, language: str) -> str:
    """Build follow-up section strictly from database follow_up_date."""
    strings = LANG_STRINGS[language]
    if not visit.follow_up_date:
        return strings["missing_info"]
    return f"{strings['followup_prefix']} {visit.follow_up_date.isoformat()}"


def assemble_full_text(
    language: str,
    main_problems_text: str,
    medicines_text: str,
    precautions_text: str,
    follow_up_text: str,
) -> str:
    strings = LANG_STRINGS[language]
    return (
        f"## {strings['problems_hdr']}\n{main_problems_text}\n\n"
        f"## {strings['meds_hdr']}\n{medicines_text}\n\n"
        f"## {strings['precautions_hdr']}\n{precautions_text}\n\n"
        f"## {strings['followup_hdr']}\n{follow_up_text}\n\n"
        f"---\n{strings['disclosure']}"
    )


def verify_summary_slots(visit: Visit, text: str) -> bool:
    """Verify every database medication dose appears verbatim in the summary text."""
    for med in visit.medications:
        if med.dose and med.dose not in text:
            return False
    if visit.follow_up_date and visit.follow_up_date.isoformat() not in text:
        return False
    return True


def draft_visit_summary(
    db: Session,
    visit: Visit,
    language: str,
    actor: User,
    wordsmith: SummaryWordsmith,
) -> Summary:
    """Draft a visit summary in the requested language. Requires verified visit."""
    if visit.verification_status != "verified":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Visit must be verified by staff before drafting a summary.",
        )
    if language not in SUPPORTED_LANGUAGES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported language.")

    diag_names = [d.name for d in visit.diagnoses]
    main_problems, precautions = wordsmith.draft_narrative(diag_names, language)
    medicines_text = build_medicines_fixed_slots(visit, language)
    follow_up_text = build_follow_up_fixed_slot(visit, language)
    full_text = assemble_full_text(language, main_problems, medicines_text, precautions, follow_up_text)

    summary = Summary(
        visit_id=visit.id,
        language=language,
        status="draft",
        main_problems_text=main_problems,
        medicines_text=medicines_text,
        precautions_text=precautions,
        follow_up_text=follow_up_text,
        full_text=full_text,
        drafted_by=actor.id,
    )
    db.add(summary)
    db.flush()
    log_audit(
        db,
        actor,
        action="summary_drafted",
        entity_type="summary",
        entity_id=summary.id,
        details={"visit_id": visit.id, "language": language},
    )
    db.commit()
    db.refresh(summary)
    return summary


def update_and_approve_summary(
    db: Session,
    summary: Summary,
    actor: User,
    main_problems_text: str,
    medicines_text: str,
    precautions_text: str,
    follow_up_text: str,
    approve: bool,
) -> Summary:
    """Doctor edits a summary draft and optionally approves it."""
    if actor.role != "doctor":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Doctor role required.")

    old_data = {
        "status": summary.status,
        "main_problems_text": summary.main_problems_text,
        "medicines_text": summary.medicines_text,
        "precautions_text": summary.precautions_text,
        "follow_up_text": summary.follow_up_text,
    }
    summary.main_problems_text = main_problems_text.strip()
    summary.medicines_text = medicines_text.strip()
    summary.precautions_text = precautions_text.strip()
    summary.follow_up_text = follow_up_text.strip()
    summary.full_text = assemble_full_text(
        summary.language,
        summary.main_problems_text,
        summary.medicines_text,
        summary.precautions_text,
        summary.follow_up_text,
    )

    if not verify_summary_slots(summary.visit, summary.full_text):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Summary must preserve all database medication doses and follow-up date.",
        )

    if approve:
        summary.status = "approved"
        summary.approved_by = actor.id
        summary.approved_at = datetime.now(timezone.utc)
        summary.rejection_reason = None
        action = "summary_approved"
    else:
        action = "summary_edited"

    db.flush()
    log_audit(
        db,
        actor,
        action=action,
        entity_type="summary",
        entity_id=summary.id,
        details={
            "old": old_data,
            "new": {
                "status": summary.status,
                "main_problems_text": summary.main_problems_text,
                "medicines_text": summary.medicines_text,
                "precautions_text": summary.precautions_text,
                "follow_up_text": summary.follow_up_text,
            },
        },
    )
    db.commit()
    db.refresh(summary)
    return summary


def reject_summary(db: Session, summary: Summary, actor: User, reason: str) -> Summary:
    """Doctor rejects a summary draft."""
    if actor.role != "doctor":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Doctor role required.")
    summary.status = "rejected"
    summary.approved_by = None
    summary.approved_at = None
    summary.rejection_reason = reason.strip() or "Rejected by doctor"
    db.flush()
    log_audit(
        db,
        actor,
        action="summary_rejected",
        entity_type="summary",
        entity_id=summary.id,
        details={"reason": summary.rejection_reason},
    )
    db.commit()
    db.refresh(summary)
    return summary


def get_approved_summary_for_patient(db: Session, patient_id: int, preferred_language: str) -> Summary | None:
    """Return the latest doctor-approved summary for a verified visit of this patient only."""
    approved = (
        db.query(Summary)
        .join(Visit, Summary.visit_id == Visit.id)
        .filter(
            Visit.patient_id == patient_id,
            Visit.verification_status == "verified",
            Summary.status == "approved",
        )
        .order_by(Summary.approved_at.desc(), Summary.id.desc())
        .all()
    )
    if not approved:
        return None
    for s in approved:
        if s.language == preferred_language:
            return s
    return approved[0]

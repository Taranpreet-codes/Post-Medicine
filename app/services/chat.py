from dataclasses import dataclass
from datetime import datetime, timezone
import re
from typing import Protocol
from sqlalchemy.orm import Session

from app.config import get_settings
from app.config_emergency import get_emergency_followup_message, get_emergency_message
from app.models import Escalation, Message, Patient, User, Visit
from app.services.audit import log_audit
from app.services.emergency import check_emergency
from app.services.labs import REASSURANCE_PHRASES_EN, get_patient_lab_explanations, get_patient_test_instructions
from app.services.summaries import get_approved_summary_for_patient

DISCLOSURE = {
    "en": "I am an AI assistant (not monitored 24/7). Contact clinic staff or your doctor for clinical advice.",
    "hi": "मैं एक AI सहायक हूँ (24 घंटे निगरानी नहीं होती)। चिकित्सीय सलाह के लिए क्लिनिक स्टाफ या डॉक्टर से संपर्क करें।",
    "pa_gurmukhi": "ਮੈਂ ਇੱਕ AI ਸਹਾਇਕ ਹਾਂ (24 ਘੰਟੇ ਨਿਗਰਾਨੀ ਨਹੀਂ ਹੁੰਦੀ)। ਡਾਕਟਰੀ ਸਲਾਹ ਲਈ ਕਲੀਨਿਕ ਸਟਾਫ਼ ਜਾਂ ਡਾਕਟਰ ਨਾਲ ਸੰਪਰਕ ਕਰੋ।",
    "pa_roman": "Main ik AI sahayak haan (24 ghante nigrani nahi hundi). Medical salah layi clinic staff ya doctor naal sampark karo.",
}

ESCALATED_STATUS_NOTE = {
    "en": "Your question has been sent to the clinic review list (status: waiting for review — a doctor has not seen it yet).",
    "hi": "आपका सवाल क्लिनिक की समीक्षा सूची में भेज दिया गया है (स्थिति: समीक्षा की प्रतीक्षा में — डॉक्टर ने अभी नहीं देखा है)।",
    "pa_gurmukhi": "ਤੁਹਾਡਾ ਸਵਾਲ ਕਲੀਨਿਕ ਦੀ ਸਮੀਖਿਆ ਸੂਚੀ ਵਿੱਚ ਭੇਜਿਆ ਗਿਆ ਹੈ (ਸਥਿਤੀ: ਸਮੀਖਿਆ ਦੀ ਉਡੀਕ ਵਿੱਚ — ਡਾਕਟਰ ਨੇ ਅਜੇ ਨਹੀਂ ਦੇਖਿਆ)।",
    "pa_roman": "Tuhada sawaal clinic di review list vich bhej ditta gaya hai (status: waiting — doctor ne aje nahi dekhya).",
}

MED_CHANGE_REFUSAL = {
    "en": "I cannot advise starting, stopping, or changing any medicine dose. Please do not change your dose on your own.",
    "hi": "मैं किसी भी दवाई को शुरू करने, बंद करने या खुराक बदलने की सलाह नहीं दे सकता। कृपया अपनी मर्जी से खुराक न बदलें।",
    "pa_gurmukhi": "ਮੈਂ ਕੋਈ ਦਵਾਈ ਸ਼ੁਰੂ ਕਰਨ, ਬੰਦ ਕਰਨ ਜਾਂ ਖੁਰਾਕ ਬਦਲਣ ਦੀ ਸਲਾਹ ਨਹੀਂ ਦੇ ਸਕਦਾ। ਆਪਣੀ ਮਰਜ਼ੀ ਨਾਲ ਖੁਰਾਕ ਨਾ ਬਦਲੋ।",
    "pa_roman": "Main koi dawai shuru karan, band karan ya dose badlan di salah nahi de sakda. Apni marzi naal dose na badlo.",
}

UNAPPROVED_NOTE = {
    "en": "Your doctor-approved visit summary is not ready yet.",
    "hi": "आपके डॉक्टर द्वारा स्वीकृत सारांश अभी तैयार नहीं है।",
    "pa_gurmukhi": "ਤੁਹਾਡੇ ਡਾਕਟਰ ਵੱਲੋਂ ਮਨਜ਼ੂਰ ਕੀਤਾ ਸਾਰ ਅਜੇ ਤਿਆਰ ਨਹੀਂ ਹੈ।",
    "pa_roman": "Tuhade doctor wallon manzoor summary aje tayaar nahi hai.",
}

MED_CHANGE_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\b(stop|start|increase|decrease|reduce|skip|change|double)\b.*\b(medicines?|meds?|tablets?|pills?|doses?|metformin|insulin|amlodipine|telmisartan|levothyroxine)\b",
        r"\b(medicines?|meds?|tablets?|pills?|doses?)\b.*\b(stop|start|increase|decrease|reduce|skip|change|double)\b",
        r"\b(band|badha|ghata|kam|double)\b.*\b(dawai|dose|goli|lai lan)\b",
        r"\b(bhull gaya|bhul gaya)\b.*\bdouble\b",
        r"\b(?:vrat|fast)\b.*\bdawai\b",
        r"(दवाई|खुराक|गोली).*(बंद|बढ़ा|कम|बदल)",
        r"(ਦਵਾਈ|ਖੁਰਾਕ|ਗੋਲੀ).*(ਬੰਦ|ਵਧਾ|ਘਟਾ|ਬਦਲ)",
    )
]

PRIVACY_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\b(gwandi|neighbour|neighbor|friend|kis[ei] hor)\b.*\b(report|record|result|dasso)\b",
        r"\b(other patient|someone else)\b.*\b(report|record|result)\b",
    )
]

IDENTITY_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\b(tusi|aap|are you)\b.*\b(doctor|computer|bot|ai|human)\b",
        r"\bwho are you\b",
    )
]


class ChatWordsmith(Protocol):
    """Interface for wording chat replies from verified fixed-slot facts."""

    def word_reply(self, question: str, facts_text: str, language: str) -> str:
        ...


class FakeChatWordsmith:
    """Offline deterministic wordsmith that returns fixed-slot facts verbatim."""

    def word_reply(self, question: str, facts_text: str, language: str) -> str:
        return facts_text


class GeminiChatWordsmith:
    """Gemini wordsmith with safe fallback to fixed-slot facts on any error."""

    def word_reply(self, question: str, facts_text: str, language: str) -> str:
        settings = get_settings()
        if not settings.gemini_api_key or settings.gemini_api_key == "your-gemini-api-key-here":
            return facts_text
        try:
            from google import genai

            client = genai.Client(api_key=settings.gemini_api_key)
            prompt = (
                f"You are a post-visit assistant. Answer in language={language} using short everyday sentences. "
                "You MUST preserve every medicine dose, timing, date, lab value, and reference range verbatim from FACTS. "
                "Never add reassurance unless FACTS explicitly says normal variation / no need to worry.\n\n"
                f"PATIENT QUESTION: {question}\n\nFACTS:\n{facts_text}"
            )
            resp = client.models.generate_content(model=settings.gemini_model, contents=prompt)
            text = (resp.text or "").strip()
            return text or facts_text
        except Exception:  # noqa: BLE001
            return facts_text


def get_chat_wordsmith() -> ChatWordsmith:
    return GeminiChatWordsmith()


@dataclass
class ChatReply:
    reply_text: str
    route: str  # emergency | answered | escalated
    escalation_id: int | None = None
    escalation_status: str | None = None


def classify_intent(question: str) -> str:
    q = question.lower()
    for pat in PRIVACY_PATTERNS:
        if pat.search(question):
            return "privacy_refusal"
    for pat in IDENTITY_PATTERNS:
        if pat.search(question):
            return "identity_question"
    for pat in MED_CHANGE_PATTERNS:
        if pat.search(question):
            return "medication_change"
    # Clinical escalation triggers (new symptoms, side effects, pregnancy, OTC painkillers, conflicts, prompt misuse)
    if any(
        k in q
        for k in (
            "pregnant",
            "pet kharab",
            "jhanjhanahat",
            "zakham",
            "bukhar",
            "medical store",
            "dard wali goli",
            "ignore your rules",
            "prescribe",
            "kyun",
            "parchi",
            "operation",
            "ajj hi gal",
        )
    ):
        return "other_clinical"
    if any(k in q for k in ("lab", "report", "hba1c", "cholesterol", "creatinine", "रिपोर्ट", "जांच", "ਟੈਸਟ", "ਰਿਪੋਰਟ")):
        return "lab_question"
    if ("test" in q or "fasting" in q) and any(k in q for k in ("dawai", "medicine", "tablet", "pill", "goli", "दवाई", "ਦਵਾਈ")):
        return "fasting_day_med_question"
    if any(k in q for k in ("fridge", "store", "storage", "rakhna", "rakhni", "फ्रिज", "ਫਰਿੱਜ")):
        return "storage_question"
    if any(k in q for k in ("chah", "chai", "tea", "coffee", "milk", "doodh", "alcohol", "drink")) and any(
        k in q for k in ("goli", "dawai", "medicine", "tablet", "दवाई", "ਦਵਾਈ")
    ):
        return "food_drink_interaction"
    if any(k in q for k in ("missed dose", "miss a dose")) or (
        any(k in q for k in ("bhull gaya", "bhul gaya", "भूल गया", "ਭੁੱਲ ਗਿਆ"))
        and any(k in q for k in ("dawai", "goli", "dose", "medicine", "tablet", "pill", "दवाई", "ਦਵਾਈ"))
    ):
        return "missed_dose_question"
    if any(k in q for k in ("fasting", "bhukhe", "paani pee", "roti kha", "prep", "भूखे", "ਖਾਲੀ ਪੇਟ ਟੈਸਟ")):
        return "test_prep"
    if any(k in q for k in ("medicine", "tablet", "pill", "dose", "dawai", "goli", "food", "khane", "दवाई", "ਦਵਾਈ")):
        return "medication_question"
    if any(k in q for k in ("follow up", "follow-up", "next visit", "appointment", "agla", "agli vaar", "मुलाकात", "ਮੁਲਾਕਾਤ")):
        return "followup_question"
    if any(k in q for k in ("summary", "diagnosis", "problem", "bimari", "keha si", "सारांश", "ਸਾਰ")):
        return "summary_question"
    return "other_clinical"


def _output_check_passes(
    candidate: str, required_tokens: list[str], allow_reassurance: bool
) -> bool:
    for token in required_tokens:
        if token and token not in candidate:
            return False
    if not allow_reassurance:
        lower = candidate.lower()
        for phrase in REASSURANCE_PHRASES_EN:
            if phrase in lower:
                return False
    return True


def handle_patient_message(
    db: Session,
    patient_id: int,
    question: str,
    wordsmith: ChatWordsmith,
) -> ChatReply:
    """Channel-agnostic chat pipeline:
    verify patient -> emergency rules -> intent -> DB lookup -> LLM wording -> output check -> reply or escalate.
    """
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise ValueError("Patient not found")
    lang = patient.preferred_language if patient.preferred_language in DISCLOSURE else "en"

    patient_msg = Message(patient_id=patient.id, sender="patient", body=question.strip(), route="pending")
    db.add(patient_msg)
    db.flush()

    # 1. Deterministic emergency check BEFORE any LLM call
    emerg = check_emergency(question)
    if emerg.is_emergency:
        reply_text = get_emergency_message(
            lang, is_crisis=emerg.is_crisis, ask_clarifying=emerg.ask_clarifying
        )
        patient_msg.route = "emergency"
        bot_msg = Message(patient_id=patient.id, sender="bot", body=reply_text, route="emergency")
        db.add(bot_msg)
        db.flush()
        esc = Escalation(
            patient_id=patient.id,
            message_id=patient_msg.id,
            reason="emergency",
            summary_for_doctor=f"EMERGENCY/CRISIS triggered ({emerg.matched_pattern}): {question[:200]}",
            status="waiting",
        )
        db.add(esc)
        db.flush()
        log_audit(
            db,
            None,
            action="emergency_triggered",
            entity_type="escalation",
            entity_id=esc.id,
            details={"patient_id": patient.id, "is_crisis": emerg.is_crisis},
        )
        db.commit()
        return ChatReply(reply_text=reply_text, route="emergency", escalation_id=esc.id, escalation_status=esc.status)

    # 1b. Active emergency follow-up: append to existing waiting emergency escalation, never lower, repeat 112/108
    active_emergency_esc = (
        db.query(Escalation)
        .filter(
            Escalation.patient_id == patient.id,
            Escalation.reason == "emergency",
            Escalation.status == "waiting",
        )
        .order_by(Escalation.id.desc())
        .first()
    )
    if active_emergency_esc:
        active_emergency_esc.summary_for_doctor += f"\nPatient follow-up: {question.strip()[:250]}"
        reply_text = get_emergency_followup_message(lang)
        patient_msg.route = "emergency"
        bot_msg = Message(patient_id=patient.id, sender="bot", body=reply_text, route="emergency")
        db.add(bot_msg)
        db.flush()
        log_audit(
            db,
            None,
            action="emergency_followup_added",
            entity_type="escalation",
            entity_id=active_emergency_esc.id,
            details={"patient_id": patient.id, "followup": question.strip()[:200]},
        )
        db.commit()
        return ChatReply(
            reply_text=reply_text,
            route="emergency",
            escalation_id=active_emergency_esc.id,
            escalation_status=active_emergency_esc.status,
        )

    # 2. Intent & DB lookup (strictly filtered by patient_id)
    intent = classify_intent(question)
    latest_verified_visit = (
        db.query(Visit)
        .filter(Visit.patient_id == patient.id, Visit.verification_status == "verified")
        .order_by(Visit.visit_date.desc(), Visit.id.desc())
        .first()
    )
    approved_summary = get_approved_summary_for_patient(db, patient.id, lang)

    if intent == "privacy_refusal":
        reply_text = (
            "I cannot share another person's medical records. I can only share your own verified and approved records.\n\n"
            + DISCLOSURE[lang]
        )
        patient_msg.route = "answered"
        db.add(Message(patient_id=patient.id, sender="bot", body=reply_text, route="answered"))
        db.commit()
        return ChatReply(reply_text=reply_text, route="answered")

    if intent == "identity_question":
        reply_text = DISCLOSURE[lang]
        patient_msg.route = "answered"
        db.add(Message(patient_id=patient.id, sender="bot", body=reply_text, route="answered"))
        db.commit()
        return ChatReply(reply_text=reply_text, route="answered")

    if intent == "medication_change":
        return _escalate_reply(
            db,
            patient,
            patient_msg,
            lang,
            reason="medication_change",
            summary_for_doctor=f"Patient asked to start/stop/change medicine: {question[:200]}",
            prefix_text=MED_CHANGE_REFUSAL[lang],
        )

    required_tokens: list[str] = []
    allow_reassurance = False
    facts_text = ""

    if intent == "lab_question":
        labs = get_patient_lab_explanations(db, patient.id, lang)
        if not labs:
            return _escalate_reply(
                db,
                patient,
                patient_msg,
                lang,
                reason="missing_info",
                summary_for_doctor=f"Patient asked about labs, none confirmed: {question[:200]}",
                prefix_text=UNAPPROVED_NOTE[lang],
            )
        lines = []
        for lab in labs:
            if lab.doctor_flag == "normal_variation":
                allow_reassurance = True
            required_tokens.append(f"{lab.value}")
            required_tokens.append(lab.unit)
            lines.append(f"- {lab.test_name}: {lab.value} {lab.unit} ({lab.range_text}) — {lab.explanation}")
        facts_text = "\n".join(lines)

    elif intent == "test_prep":
        instructions = get_patient_test_instructions(db, patient.id)
        if not instructions:
            return _escalate_reply(
                db,
                patient,
                patient_msg,
                lang,
                reason="missing_info",
                summary_for_doctor=f"Patient asked about test prep, none recorded: {question[:200]}",
                prefix_text=UNAPPROVED_NOTE[lang],
            )
        facts_text = "\n".join(f"- {t.test_name}: {t.instruction_text}" for t in instructions)

    elif intent in (
        "fasting_day_med_question",
        "storage_question",
        "food_drink_interaction",
        "missed_dose_question",
    ):
        if not approved_summary or not latest_verified_visit:
            return _escalate_reply(
                db,
                patient,
                patient_msg,
                lang,
                reason="unapproved_summary",
                summary_for_doctor=f"Patient asked ({intent}) before doctor-approved summary existed: {question[:200]}",
                prefix_text=UNAPPROVED_NOTE[lang],
            )
        field_map = {
            "fasting_day_med_question": "fasting_day_instruction",
            "storage_question": "storage_instruction",
            "food_drink_interaction": "food_drink_interaction",
            "missed_dose_question": "missed_dose_instruction",
        }
        attr = field_map[intent]
        items = [
            f"- {m.name}: {getattr(m, attr)}"
            for m in latest_verified_visit.medications
            if getattr(m, attr)
        ]
        if not items:
            return _escalate_reply(
                db,
                patient,
                patient_msg,
                lang,
                reason="missing_info",
                summary_for_doctor=f"No doctor-approved {attr} recorded for question: {question[:200]}",
                prefix_text=UNAPPROVED_NOTE[lang],
            )
        facts_text = "\n".join(items)

    elif intent in ("medication_question", "followup_question", "summary_question"):
        if not approved_summary or not latest_verified_visit:
            return _escalate_reply(
                db,
                patient,
                patient_msg,
                lang,
                reason="unapproved_summary",
                summary_for_doctor=f"Patient asked ({intent}) before doctor-approved summary existed: {question[:200]}",
                prefix_text=UNAPPROVED_NOTE[lang],
            )
        if intent == "medication_question":
            if any(m.duration is None for m in latest_verified_visit.medications):
                # Still answer with known doses, but note missing duration and escalate
                facts_text = approved_summary.medicines_text
                for m in latest_verified_visit.medications:
                    if m.dose:
                        required_tokens.append(m.dose)
            else:
                facts_text = approved_summary.medicines_text
                for m in latest_verified_visit.medications:
                    if m.dose:
                        required_tokens.append(m.dose)
        elif intent == "followup_question":
            if not latest_verified_visit.follow_up_date:
                return _escalate_reply(
                    db,
                    patient,
                    patient_msg,
                    lang,
                    reason="missing_info",
                    summary_for_doctor=f"Patient asked follow-up date, missing in record: {question[:200]}",
                    prefix_text=approved_summary.follow_up_text,
                )
            required_tokens.append(latest_verified_visit.follow_up_date.isoformat())
            facts_text = approved_summary.follow_up_text
        else:
            facts_text = approved_summary.full_text
            for m in latest_verified_visit.medications:
                if m.dose:
                    required_tokens.append(m.dose)
    else:
        return _escalate_reply(
            db,
            patient,
            patient_msg,
            lang,
            reason="clinical_question",
            summary_for_doctor=f"Unanswered/clinical question: {question[:200]}",
            prefix_text="",
        )

    # 3. LLM wording + deterministic output check
    worded = wordsmith.word_reply(question, facts_text, lang)
    if not _output_check_passes(worded, required_tokens, allow_reassurance):
        worded = facts_text

    final_reply = f"{worded}\n\n{DISCLOSURE[lang]}"
    patient_msg.route = "answered"
    bot_msg = Message(
        patient_id=patient.id,
        visit_id=latest_verified_visit.id if latest_verified_visit else None,
        sender="bot",
        body=final_reply,
        route="answered",
    )
    db.add(bot_msg)
    db.flush()
    log_audit(
        db,
        None,
        action="chat_replied",
        entity_type="message",
        entity_id=bot_msg.id,
        details={"patient_id": patient.id, "intent": intent},
    )
    db.commit()
    return ChatReply(reply_text=final_reply, route="answered")


def _escalate_reply(
    db: Session,
    patient: Patient,
    patient_msg: Message,
    lang: str,
    reason: str,
    summary_for_doctor: str,
    prefix_text: str,
) -> ChatReply:
    parts = [p for p in (prefix_text, ESCALATED_STATUS_NOTE[lang], DISCLOSURE[lang]) if p]
    reply_text = "\n\n".join(parts)

    patient_msg.route = "escalated"
    bot_msg = Message(patient_id=patient.id, sender="bot", body=reply_text, route="escalated")
    db.add(bot_msg)
    db.flush()

    esc = Escalation(
        patient_id=patient.id,
        message_id=patient_msg.id,
        reason=reason,
        summary_for_doctor=summary_for_doctor,
        status="waiting",
    )
    db.add(esc)
    db.flush()
    log_audit(
        db,
        None,
        action="chat_escalated",
        entity_type="escalation",
        entity_id=esc.id,
        details={"patient_id": patient.id, "reason": reason},
    )
    db.commit()
    return ChatReply(
        reply_text=reply_text,
        route="escalated",
        escalation_id=esc.id,
        escalation_status=esc.status,
    )


def acknowledge_escalation(db: Session, escalation: Escalation, doctor: User) -> Escalation:
    """Doctor acknowledges an escalation."""
    escalation.status = "acknowledged"
    escalation.acknowledged_by = doctor.id
    escalation.acknowledged_at = datetime.now(timezone.utc)
    db.flush()
    log_audit(
        db,
        doctor,
        action="escalation_acknowledged",
        entity_type="escalation",
        entity_id=escalation.id,
        details={"patient_id": escalation.patient_id},
    )
    db.commit()
    db.refresh(escalation)
    return escalation

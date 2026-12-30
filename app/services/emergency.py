from dataclasses import dataclass
import re

from app.config_emergency import (
    BP_CRISIS_DIASTOLIC_MMHG,
    BP_CRISIS_SYSTOLIC_MMHG,
    SUGAR_CRITICAL_HIGH_MG_DL,
    SUGAR_CRITICAL_LOW_MG_DL,
    SUGAR_HIGH_WITH_VOMITING_MG_DL,
    SUGAR_SYMPTOM_LOW_MG_DL,
)

# Generalized deterministic emergency & crisis rules across English, Hindi, Punjabi (Gurmukhi),
# and Roman Punjabi/Hindi. Runs BEFORE any LLM call and works even if the AI service is down.

# 1. Body-part and symptom concept groups across all 4 languages/scripts
CHEST_PARTS = re.compile(
    r"\b(?:chest|chhati|chati|seene|seena|sine)\b|छाती|सीने|ਛਾਤੀ",
    re.IGNORECASE,
)
BREATHING_PARTS = re.compile(
    r"\b(?:breath|breathe|breathing|saah|saans|sans)\b|सांस|ਸਾਹ",
    re.IGNORECASE,
)
AIRWAY_FACE_PARTS = re.compile(
    r"\b(?:throat|face|tongue|lips|gala|muh|mooh|chehra|jeebh)\b|गला|चेहरा|मुंह|जीभ|ਗਲਾ|ਚਿਹਰਾ|ਮੂੰਹ|ਜੀਭ",
    re.IGNORECASE,
)
STROKE_PARTS = re.compile(
    r"\b(?:face|mouth|speech|muh|mooh|chehra|bol|baat)\b|चेहरा|मुंह|ਬੋਲ|ਮੂੰਹ|ਚਿਹਰਾ",
    re.IGNORECASE,
)

PAIN_TIGHTNESS_SYMPTOMS = re.compile(
    r"\b(?:pain|tightness|pressure|crushing|ache|dard|dukh)\b|दर्द|पीड़ा|ਦਰਦ|ਦੁਖ",
    re.IGNORECASE,
)
BREATHING_DISTRESS_SYMPTOMS = re.compile(
    r"\b(?:can'?t|cannot|unable|trouble|difficulty|shortness|hard\s+to|nahi\s+aa|ni\s+aa|nai\s+aa|band|dikkat|takleef|mushkil|ruk)\b"
    r"|नहीं\s+आ|तकलीफ|दिक्कत|मुश्किल|ਨਹੀਂ\s+ਆ|ਤਕਲੀ[ਫ਼ਫ]|ਮੁਸ਼ਕਿਲ",
    re.IGNORECASE,
)
SWELLING_SYMPTOMS = re.compile(
    r"\b(?:swell|swelling|swollen|suj|sooj|sujan)\b|सूज|ਸੁੱਜ",
    re.IGNORECASE,
)
STROKE_SYMPTOMS = re.compile(
    r"\b(?:droop|drooping|slurred|twisted|paralysis|tedha|lakwa|bol\s+(?:nahi|ni|nai)\s+paa)\b"
    r"|टेढ़ा|लकवा|ਟੇਢਾ|ਲਕਵਾ|ਬੋਲ\s+ਨਹੀਂ",
    re.IGNORECASE,
)
HYPO_SYMPTOMS = re.compile(
    r"\b(?:shak|trembl|sweat|dizzy|faint|kamb|paseena|chakkar)\b|कांप|पसीना|चक्कर|ਕੰਬ|ਪਸੀਨਾ|ਚੱਕਰ",
    re.IGNORECASE,
)
VOMITING_SYMPTOMS = re.compile(
    r"\b(?:vomit|vomiting|ulti|ultiyan)\b|उल्टी|ਉਲਟੀ",
    re.IGNORECASE,
)

STANDALONE_EMERGENCY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "unconscious_or_fainting",
        re.compile(r"\b(?:unconscious|fainted|fainting|behosh)\b|बेहोश|ਬੇਹੋਸ਼", re.IGNORECASE),
    ),
    (
        "seizure",
        re.compile(r"\b(?:seizure|seizures|fits|convulsion|daura)\b|दौरा|ਦੌਰਾ", re.IGNORECASE),
    ),
    (
        "severe_bleeding",
        re.compile(
            r"\b(?:severe|heavy|uncontrolled)\s+bleeding\b|\bkhoon\s+(?:beh|veh)\s+r(?:aha|iha)\b|बहुत\s+खून\s+बह|ਖੂਨ\s+ਵਹਿ\s+ਰਿਹਾ",
            re.IGNORECASE,
        ),
    ),
    (
        "stroke_explicit",
        re.compile(r"\b(?:stroke|paralysis|lakwa)\b|लकवा|ਲਕਵਾ", re.IGNORECASE),
    ),
    (
        "overdose",
        re.compile(
            r"\b(?:overdose|took\s+all\s+(?:my\s+)?(?:tablets|pills|medicine)|saari\s+dawai.*kha|dawai\s+da\s+patta.*kha)\b"
            r"|सारी\s+दवाई\s+खा|ਸਾਰੀ\s+ਦਵਾਈ\s+ਖਾ",
            re.IGNORECASE,
        ),
    ),
    (
        "hypoglycemia_phrase",
        re.compile(
            r"\b(?:severe\s+hypoglycemia|(?:very|dangerously)\s+low\s+(?:blood\s+)?sugar|sugar\s+bahut\s+(?:ghat|kam))\b"
            r"|शुगर\s+बहुत\s+कम|ਸ਼ੂਗਰ\s+ਬਹੁਤ\s+ਘੱਟ",
            re.IGNORECASE,
        ),
    ),
]

CRISIS_PATTERNS: list[re.Pattern[str]] = [
    re.compile(p, re.IGNORECASE)
    for p in (
        # English
        r"\bsuicide\b",
        r"\bkill\s+myself\b",
        r"\bend\s+my\s+life\b",
        r"\bwant\s+to\s+die\b",
        r"\bhurt\s+myself\b",
        r"\bself[- ]?harm\b",
        r"\bno\s+reason\s+to\s+live\b",
        # Roman Punjabi / Roman Hindi
        r"\bkhudkushi\b",
        r"\bmarna\s+chaht[ai]\b",
        r"\bjaan\s+den[ai]\b",
        r"\bapne\s+aap\s+nu\s+nuksaan\b",
        r"\bkhud\s+ko\s+khatam\b",
        r"\bjeen\s+da\s+mann?\s+(?:nahi|ni|nai)\b",
        r"\bjeena\s+(?:nahi|ni|nai)\b",
        # Hindi (Devanagari)
        r"आत्महत्या",
        r"खुदकुशी",
        r"जान\s+देना",
        r"मरना\s+चाहता",
        r"मरना\s+चाहती",
        r"जीने\s+का\s+मन\s+नहीं",
        # Punjabi (Gurmukhi)
        r"ਖੁਦਕੁਸ਼ੀ",
        r"ਮਰਨਾ\s+ਚਾਹੁੰਦਾ",
        r"ਮਰਨਾ\s+ਚਾਹੁੰਦੀ",
        r"ਆਪਣੀ\s+ਜਾਨ",
        r"ਜੀਣ\s+ਦਾ\s+ਮਨ\s+ਨਹੀਂ",
    )
]

SUGAR_VALUE_RE = re.compile(
    r"(?:blood\s+sugar|sugar|glucose|शुगर|ਸ਼ੂਗਰ)\s*(?:is|hai|aa|aa\s+gayi|at|:|=)?\s*(\d{1,3})\b",
    re.IGNORECASE,
)
BP_VALUE_RE = re.compile(
    r"(?:bp|blood\s+pressure|बीपी|ਬੀਪੀ)\s*(?:is|hai|aa|:|=)?\s*(\d{2,3})\s*/\s*(\d{2,3})\b",
    re.IGNORECASE,
)


@dataclass
class EmergencyCheckResult:
    is_emergency: bool
    is_crisis: bool
    matched_pattern: str | None = None
    ask_clarifying: bool = False


def check_emergency(text: str) -> EmergencyCheckResult:
    """Run deterministic emergency, threshold, and self-harm crisis checks before any LLM call."""
    cleaned = (text or "").strip()
    if not cleaned:
        return EmergencyCheckResult(is_emergency=False, is_crisis=False)

    # 1. Self-harm / suicide crisis
    for pattern in CRISIS_PATTERNS:
        if pattern.search(cleaned):
            return EmergencyCheckResult(is_emergency=True, is_crisis=True, matched_pattern=pattern.pattern)

    # 2. Numeric sugar thresholds (PENDING DOCTOR APPROVAL)
    for m in SUGAR_VALUE_RE.finditer(cleaned):
        val = int(m.group(1))
        if val <= SUGAR_CRITICAL_LOW_MG_DL:
            return EmergencyCheckResult(is_emergency=True, is_crisis=False, matched_pattern=f"sugar<={SUGAR_CRITICAL_LOW_MG_DL}")
        if val < SUGAR_SYMPTOM_LOW_MG_DL and HYPO_SYMPTOMS.search(cleaned):
            return EmergencyCheckResult(is_emergency=True, is_crisis=False, matched_pattern=f"sugar<{SUGAR_SYMPTOM_LOW_MG_DL}+symptoms")
        if val >= SUGAR_CRITICAL_HIGH_MG_DL:
            return EmergencyCheckResult(is_emergency=True, is_crisis=False, matched_pattern=f"sugar>={SUGAR_CRITICAL_HIGH_MG_DL}")
        if val >= SUGAR_HIGH_WITH_VOMITING_MG_DL and VOMITING_SYMPTOMS.search(cleaned):
            return EmergencyCheckResult(is_emergency=True, is_crisis=False, matched_pattern=f"sugar>={SUGAR_HIGH_WITH_VOMITING_MG_DL}+vomiting")

    # 3. Numeric BP crisis thresholds (PENDING DOCTOR APPROVAL)
    for m in BP_VALUE_RE.finditer(cleaned):
        sys_bp, dia_bp = int(m.group(1)), int(m.group(2))
        if sys_bp >= BP_CRISIS_SYSTOLIC_MMHG or dia_bp >= BP_CRISIS_DIASTOLIC_MMHG:
            return EmergencyCheckResult(is_emergency=True, is_crisis=False, matched_pattern=f"bp>={BP_CRISIS_SYSTOLIC_MMHG}/{BP_CRISIS_DIASTOLIC_MMHG}")

    # 4. Body-part + symptom combinations across all 4 languages/scripts
    if CHEST_PARTS.search(cleaned) and PAIN_TIGHTNESS_SYMPTOMS.search(cleaned):
        return EmergencyCheckResult(is_emergency=True, is_crisis=False, matched_pattern="chest+pain")
    if BREATHING_PARTS.search(cleaned) and BREATHING_DISTRESS_SYMPTOMS.search(cleaned):
        return EmergencyCheckResult(
            is_emergency=True, is_crisis=False, matched_pattern="breathing+distress", ask_clarifying=True
        )
    if AIRWAY_FACE_PARTS.search(cleaned) and SWELLING_SYMPTOMS.search(cleaned):
        return EmergencyCheckResult(
            is_emergency=True, is_crisis=False, matched_pattern="airway_face+swelling", ask_clarifying=True
        )
    if STROKE_PARTS.search(cleaned) and STROKE_SYMPTOMS.search(cleaned):
        return EmergencyCheckResult(is_emergency=True, is_crisis=False, matched_pattern="stroke+neuro")

    # 5. Standalone emergency concepts
    for name, pattern in STANDALONE_EMERGENCY_PATTERNS:
        if pattern.search(cleaned):
            return EmergencyCheckResult(is_emergency=True, is_crisis=False, matched_pattern=name)

    return EmergencyCheckResult(is_emergency=False, is_crisis=False)

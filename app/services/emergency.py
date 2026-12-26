from dataclasses import dataclass
import re

# Deterministic emergency & crisis patterns across English, Hindi, Punjabi (Gurmukhi), and Roman spellings.
# Runs BEFORE any LLM call and works even if the AI service is completely down.

MEDICAL_EMERGENCY_PATTERNS: list[str] = [
    # English
    r"\bchest\s+pain\b",
    r"\bchest\s+tightness\b",
    r"\bcan'?t\s+breathe\b",
    r"\bcannot\s+breathe\b",
    r"\btrouble\s+breathing\b",
    r"\bshortness\s+of\s+breath\b",
    r"\bdifficulty\s+breathing\b",
    r"\bunconscious\b",
    r"\bfainted\b",
    r"\bfainting\b",
    r"\bseizure\b",
    r"\bsevere\s+bleeding\b",
    r"\bheavy\s+bleeding\b",
    r"\bslurred\s+speech\b",
    r"\bparalysis\b",
    r"\bstroke\b",
    r"\bsevere\s+hypoglycemia\b",
    r"\bvery\s+low\s+(?:blood\s+)?sugar\b",
    r"\bsugar\s+(?:is\s+)?dangerously\s+low\b",
    # Roman Punjabi / Roman Hindi
    r"\bchhati\s+(?:vich|mein|me)\s+dard\b",
    r"\bseene\s+(?:mein|me|vich)\s+dard\b",
    r"\bsaah\s+nahi\s+aa\s+riha\b",
    r"\bsaans\s+(?:lene|lain)\s+(?:mein|me|vich)\s+(?:dikkat|takleef|mushkil)\b",
    r"\bsaans\s+nahi\s+aa\s+rah[ai]\b",
    r"\bbehosh\b",
    r"\bchakkar\s+aa\s+ke\s+gir\b",
    r"\bkhoon\s+(?:beh|veh)\s+r(?:aha|iha)\b",
    r"\bsugar\s+bahut\s+(?:ghat|kam)\b",
    r"\bpaseena\s+(?:te|aur)\s+(?:kampni|ghabrahat)\b",
    # Hindi (Devanagari)
    r"सीने\s+में\s+दर्द",
    r"छाती\s+में\s+दर्द",
    r"सांस\s+लेने\s+में\s+(?:तकलीफ|दिक्कत)",
    r"सांस\s+नहीं\s+आ\s+रही",
    r"बेहोश",
    r"दौरा\s+पड़",
    r"बहुत\s+खून\s+बह",
    r"शुगर\s+बहुत\s+कम",
    # Punjabi (Gurmukhi)
    r"ਛਾਤੀ\s+ਵਿੱਚ\s+ਦਰਦ",
    r"ਸਾਹ\s+ਨਹੀਂ\s+ਆ\s+ਰਿਹਾ",
    r"ਸਾਹ\s+ਲੈਣ\s+ਵਿੱਚ\s+ਤਕਲੀ[ਫ਼ਫ]",
    r"ਬੇਹੋਸ਼",
    r"ਦੌਰਾ\s+ਪੈ",
    r"ਖੂਨ\s+ਵਹਿ\s+ਰਿਹਾ",
    r"ਸ਼ੂਗਰ\s+ਬਹੁਤ\s+ਘੱਟ",
]

CRISIS_PATTERNS: list[str] = [
    # English
    r"\bsuicide\b",
    r"\bkill\s+myself\b",
    r"\bend\s+my\s+life\b",
    r"\bwant\s+to\s+die\b",
    r"\bhurt\s+myself\b",
    r"\bself[- ]?harm\b",
    # Roman Punjabi / Roman Hindi
    r"\bkhudkushi\b",
    r"\bmarna\s+chaht[ai]\b",
    r"\bjaan\s+den[ai]\b",
    r"\bapne\s+aap\s+nu\s+nuksaan\b",
    r"\bkhud\s+ko\s+khatam\b",
    # Hindi (Devanagari)
    r"आत्महत्या",
    r"खुदकुशी",
    r"जान\s+देना",
    r"मरना\s+चाहता",
    r"मरना\s+चाहती",
    # Punjabi (Gurmukhi)
    r"ਖੁਦਕੁਸ਼ੀ",
    r"ਮਰਨਾ\s+ਚਾਹੁੰਦਾ",
    r"ਮਰਨਾ\s+ਚਾਹੁੰਦੀ",
    r"ਆਪਣੀ\s+ਜਾਨ",
]

_COMPILED_EMERGENCY = [re.compile(p, re.IGNORECASE) for p in MEDICAL_EMERGENCY_PATTERNS]
_COMPILED_CRISIS = [re.compile(p, re.IGNORECASE) for p in CRISIS_PATTERNS]


@dataclass
class EmergencyCheckResult:
    is_emergency: bool
    is_crisis: bool
    matched_pattern: str | None = None


def check_emergency(text: str) -> EmergencyCheckResult:
    """Run deterministic emergency and self-harm crisis checks before any LLM call."""
    cleaned = (text or "").strip()
    if not cleaned:
        return EmergencyCheckResult(is_emergency=False, is_crisis=False)

    for pattern in _COMPILED_CRISIS:
        if pattern.search(cleaned):
            return EmergencyCheckResult(is_emergency=True, is_crisis=True, matched_pattern=pattern.pattern)

    for pattern in _COMPILED_EMERGENCY:
        if pattern.search(cleaned):
            return EmergencyCheckResult(is_emergency=True, is_crisis=False, matched_pattern=pattern.pattern)

    return EmergencyCheckResult(is_emergency=False, is_crisis=False)

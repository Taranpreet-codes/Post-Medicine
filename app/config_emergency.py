"""Emergency and crisis wording configuration.

STATUS: PENDING DOCTOR APPROVAL
Safety rule (AGENTS.md #9): Emergency and crisis wording lives in one config file,
marked PENDING DOCTOR APPROVAL until approved by the doctor.
"""

EMERGENCY_WORDING_STATUS = "PENDING DOCTOR APPROVAL"

EMERGENCY_RESPONSES: dict[str, str] = {
    "en": (
        "EMERGENCY: Please call 112 or 108 immediately and go to the nearest emergency department. "
        "Do not wait for clinic staff or a doctor to reply here. "
        "I am an AI assistant and messages are not monitored around the clock."
    ),
    "hi": (
        "आपातकाल (EMERGENCY): कृपया तुरंत 112 या 108 पर कॉल करें और नजदीकी इमरजेंसी विभाग में जाएं। "
        "यहाँ क्लिनिक स्टाफ या डॉक्टर के जवाब का इंतज़ार न करें। "
        "मैं एक AI सहायक हूँ और संदेशों की 24 घंटे निगरानी नहीं होती।"
    ),
    "pa_gurmukhi": (
        "ਐਮਰਜੈਂਸੀ (EMERGENCY): ਕਿਰਪਾ ਕਰਕੇ ਤੁਰੰਤ 112 ਜਾਂ 108 'ਤੇ ਕਾਲ ਕਰੋ ਅਤੇ ਨਜ਼ਦੀਕੀ ਐਮਰਜੈਂਸੀ ਵਿਭਾਗ ਵਿੱਚ ਜਾਓ। "
        "ਇੱਥੇ ਕਲੀਨਿਕ ਸਟਾਫ਼ ਜਾਂ ਡਾਕਟਰ ਦੇ ਜਵਾਬ ਦੀ ਉਡੀਕ ਨਾ ਕਰੋ। "
        "ਮੈਂ ਇੱਕ AI ਸਹਾਇਕ ਹਾਂ ਅਤੇ ਸੁਨੇਹਿਆਂ ਦੀ 24 ਘੰਟੇ ਨਿਗਰਾਨੀ ਨਹੀਂ ਹੁੰਦੀ।"
    ),
    "pa_roman": (
        "EMERGENCY: Kirpa karke turant 112 ya 108 te call karo ate nazdeeki emergency department vich jao. "
        "Ethe clinic staff ya doctor de jawab da intezaar na karo. "
        "Main ik AI sahayak haan ate sunehayan di 24 ghante nigrani nahi hundi."
    ),
}

CRISIS_ADDON: dict[str, str] = {
    "en": " If you are having thoughts of self-harm, you can also call Tele-MANAS at 14416 (24/7) or reach out to someone with you right now.",
    "hi": " यदि आपके मन में खुद को नुकसान पहुँचाने के विचार आ रहे हैं, तो आप Tele-MANAS हेल्पलाइन 14416 (24/7) पर भी कॉल कर सकते हैं।",
    "pa_gurmukhi": " ਜੇ ਤੁਹਾਡੇ ਮਨ ਵਿੱਚ ਆਪਣੇ ਆਪ ਨੂੰ ਨੁਕਸਾਨ ਪਹੁੰਚਾਉਣ ਦੇ ਵਿਚਾਰ ਆ ਰਹੇ ਹਨ, ਤਾਂ ਤੁਸੀਂ Tele-MANAS 14416 (24/7) 'ਤੇ ਵੀ ਕਾਲ ਕਰ ਸਕਦੇ ਹੋ।",
    "pa_roman": " Je tuhade man vich apne aap nu nuksaan pahunchaun de vichaar aa rahe han, taan tusi Tele-MANAS 14416 (24/7) te vi call kar sakde ho.",
}


def get_emergency_message(language: str, is_crisis: bool = False) -> str:
    """Return approved/pending emergency wording in the patient's language."""
    lang = language if language in EMERGENCY_RESPONSES else "en"
    msg = EMERGENCY_RESPONSES[lang]
    if is_crisis:
        msg += CRISIS_ADDON[lang]
    return msg

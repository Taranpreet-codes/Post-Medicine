"""Emergency and crisis wording configuration.

STATUS: PENDING DOCTOR APPROVAL
Safety rule (AGENTS.md #9): Emergency and crisis wording lives in one config file,
marked PENDING DOCTOR APPROVAL until approved by the doctor.
"""

EMERGENCY_WORDING_STATUS = "PENDING DOCTOR APPROVAL"

# Numeric emergency thresholds (PENDING DOCTOR APPROVAL)
EMERGENCY_THRESHOLDS_STATUS = "PENDING DOCTOR APPROVAL"
SUGAR_CRITICAL_LOW_MG_DL = 60
SUGAR_SYMPTOM_LOW_MG_DL = 70
SUGAR_HIGH_WITH_VOMITING_MG_DL = 300
SUGAR_CRITICAL_HIGH_MG_DL = 350
BP_CRISIS_SYSTOLIC_MMHG = 180
BP_CRISIS_DIASTOLIC_MMHG = 120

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

# Clarifying question shown ONLY AFTER the 112/108 advice for breathing / swelling emergencies (PENDING DOCTOR APPROVAL)
EMERGENCY_CLARIFY_AFTER_ADVICE: dict[str, str] = {
    "en": (
        " Do not wait to reply before getting help. If you are already getting help, "
        "you may share: since when did this start, is it getting worse, and which medicine was taken?"
    ),
    "hi": (
        " मदद लेने से पहले जवाब देने का इंतज़ार न करें। यदि आप मदद ले रहे हैं, "
        "तो बताएं: यह कब से शुरू हुआ, क्या यह बढ़ रहा है, और कौन-सी दवाई ली थी?"
    ),
    "pa_gurmukhi": (
        " ਮਦਦ ਲੈਣ ਤੋਂ ਪਹਿਲਾਂ ਜਵਾਬ ਦੇਣ ਦੀ ਉਡੀਕ ਨਾ ਕਰੋ। ਜੇ ਤੁਸੀਂ ਮਦਦ ਲੈ ਰਹੇ ਹੋ, "
        "ਤਾਂ ਦੱਸੋ: ਇਹ ਕਦੋਂ ਤੋਂ ਸ਼ੁਰੂ ਹੋਇਆ, ਕੀ ਇਹ ਵੱਧ ਰਿਹਾ ਹੈ, ਅਤੇ ਕਿਹੜੀ ਦਵਾਈ ਲਈ ਸੀ?"
    ),
    "pa_roman": (
        " Madad lain ton pehlan jawab den da intezaar na karo. Je tusi madad lai rahe ho, "
        "taan dasso: eh kadon ton shuru hoya, ki eh vadh riha hai, ate kehdi dawai layi si?"
    ),
}

# Repeated emergency advice when a patient replies to an active emergency escalation (PENDING DOCTOR APPROVAL)
EMERGENCY_FOLLOWUP_REPEAT: dict[str, str] = {
    "en": (
        "Thank you — your update has been added for the doctor. Even if symptoms feel mild or better, "
        "this remains an emergency. Please call 112 or 108 or go to the nearest emergency department now; "
        "do not wait to reply before getting help."
    ),
    "hi": (
        "धन्यवाद — आपका अपडेट डॉक्टर के लिए जोड़ दिया गया है। भले ही लक्षण हल्के लगें या बेहतर महसूस हो, "
        "यह अभी भी आपातकाल है। कृपया तुरंत 112 या 108 पर कॉल करें या नजदीकी इमरजेंसी विभाग में जाएं; "
        "मदद लेने से पहले जवाब देने का इंतज़ार न करें।"
    ),
    "pa_gurmukhi": (
        "ਧੰਨਵਾਦ — ਤੁਹਾਡਾ ਅੱਪਡੇਟ ਡਾਕਟਰ ਲਈ ਜੋੜ ਦਿੱਤਾ ਗਿਆ ਹੈ। ਭਾਵੇਂ ਲੱਛਣ ਹਲਕੇ ਲੱਗਣ ਜਾਂ ਬਿਹਤਰ ਮਹਿਸੂਸ ਹੋਵੇ, "
        "ਇਹ ਅਜੇ ਵੀ ਐਮਰਜੈਂਸੀ ਹੈ। ਕਿਰਪਾ ਕਰਕੇ ਤੁਰੰਤ 112 ਜਾਂ 108 'ਤੇ ਕਾਲ ਕਰੋ ਜਾਂ ਨਜ਼ਦੀਕੀ ਐਮਰਜੈਂਸੀ ਵਿਭਾਗ ਵਿੱਚ ਜਾਓ; "
        "ਮਦਦ ਲੈਣ ਤੋਂ ਪਹਿਲਾਂ ਜਵਾਬ ਦੇਣ ਦੀ ਉਡੀਕ ਨਾ ਕਰੋ।"
    ),
    "pa_roman": (
        "Dhanyawad — tuhada update doctor layi jod ditta gaya hai. Bhaaven lakshan halke laggan ya behtar mehsoos hove, "
        "eh aje vi emergency hai. Kirpa karke turant 112 ya 108 te call karo ya nazdeeki emergency department vich jao; "
        "madad lain ton pehlan jawab den da intezaar na karo."
    ),
}


def get_emergency_message(
    language: str, is_crisis: bool = False, ask_clarifying: bool = False
) -> str:
    """Return emergency wording in the patient's language. Clarifying question is always AFTER 112/108."""
    lang = language if language in EMERGENCY_RESPONSES else "en"
    msg = EMERGENCY_RESPONSES[lang]
    if is_crisis:
        msg += CRISIS_ADDON[lang]
    if ask_clarifying:
        msg += EMERGENCY_CLARIFY_AFTER_ADVICE[lang]
    return msg


def get_emergency_followup_message(language: str) -> str:
    """Return repeated emergency advice for follow-up updates; never lowers severity."""
    lang = language if language in EMERGENCY_FOLLOWUP_REPEAT else "en"
    return EMERGENCY_FOLLOWUP_REPEAT[lang]

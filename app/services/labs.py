from dataclasses import dataclass
from sqlalchemy.orm import Session

from app.models import LabResult, TestInstruction, Visit

REASSURANCE_PHRASES_EN = ("no need to worry", "nothing to worry", "don't worry")

LAB_STRINGS: dict[str, dict] = {
    "pa_gurmukhi": {
        "range_label": "ਆਮ ਸੀਮਾ",
        "range_missing": "ਹਵਾਲਾ ਸੀਮਾ ਦਰਜ ਨਹੀਂ",
        "out_of_range": "ਸੀਮਾ ਤੋਂ ਬਾਹਰ",
        "within_range": "ਸੀਮਾ ਦੇ ਅੰਦਰ",
        "flags": {
            "normal_variation": "ਡਾਕਟਰ ਨੇ ਇਸਨੂੰ ਸਧਾਰਨ ਫ਼ਰਕ (normal variation) ਦੱਸਿਆ ਹੈ — ਚਿੰਤਾ ਕਰਨ ਦੀ ਕੋਈ ਲੋੜ ਨਹੀਂ ਹੈ।",
            "repeat": "ਡਾਕਟਰ ਨੇ ਇਹ ਟੈਸਟ ਦੁਬਾਰਾ ਕਰਵਾਉਣ ਲਈ ਕਿਹਾ ਹੈ। ਕਿਰਪਾ ਕਰਕੇ ਕਲੀਨਿਕ ਨਾਲ ਸੰਪਰਕ ਕਰੋ।",
            "action": "ਇਸ ਰਿਪੋਰਟ 'ਤੇ ਡਾਕਟਰ ਦੀ ਸਲਾਹ ਜ਼ਰੂਰੀ ਹੈ। ਕਿਰਪਾ ਕਰਕੇ ਜਲਦੀ ਕਲੀਨਿਕ ਜਾਂ ਡਾਕਟਰ ਨਾਲ ਸੰਪਰਕ ਕਰੋ।",
            "unreviewed": "ਡਾਕਟਰ ਨੇ ਅਜੇ ਇਸ ਰਿਪੋਰਟ ਦੀ ਜਾਂਚ ਨਹੀਂ ਕੀਤੀ ਹੈ। ਕਿਰਪਾ ਕਰਕੇ ਡਾਕਟਰ ਦੀ ਸਮੀਖਿਆ ਦੀ ਉਡੀਕ ਕਰੋ ਜਾਂ ਕਲੀਨਿਕ ਨਾਲ ਸੰਪਰਕ ਕਰੋ।",
        },
    },
    "pa_roman": {
        "range_label": "Normal range",
        "range_missing": "Reference range darj nahi",
        "out_of_range": "Range ton baahar",
        "within_range": "Range de andar",
        "flags": {
            "normal_variation": "Doctor ne is nu normal variation dassya hai — chinta karan di koi lod nahi hai.",
            "repeat": "Doctor ne eh test dubara karwaun layi keha hai. Kirpa karke clinic naal sampark karo.",
            "action": "Is report te doctor di salah zaroori hai. Kirpa karke jaldi clinic ya doctor naal sampark karo.",
            "unreviewed": "Doctor ne aje is report di jaanch nahi kiti hai. Kirpa karke doctor de review da intezaar karo ya clinic naal sampark karo.",
        },
    },
    "hi": {
        "range_label": "सामान्य सीमा",
        "range_missing": "संदर्भ सीमा दर्ज नहीं है",
        "out_of_range": "सीमा से बाहर",
        "within_range": "सीमा के भीतर",
        "flags": {
            "normal_variation": "डॉक्टर ने इसे सामान्य उतार-चढ़ाव (normal variation) बताया है — चिंता करने की कोई जरूरत नहीं है।",
            "repeat": "डॉक्टर ने यह जांच दोबारा कराने के लिए कहा है। कृपया क्लिनिक से संपर्क करें।",
            "action": "इस रिपोर्ट पर डॉक्टर की सलाह आवश्यक है। कृपया जल्द ही क्लिनिक या डॉक्टर से संपर्क करें।",
            "unreviewed": "डॉक्टर ने अभी इस रिपोर्ट की समीक्षा नहीं की है। कृपया डॉक्टर की समीक्षा की प्रतीक्षा करें या क्लिनिक से संपर्क करें।",
        },
    },
    "en": {
        "range_label": "Reference range",
        "range_missing": "Reference range not recorded",
        "out_of_range": "Outside reference range",
        "within_range": "Within reference range",
        "flags": {
            "normal_variation": "Your doctor marked this as normal variation — there is no need to worry.",
            "repeat": "Your doctor asked to repeat this test. Please contact the clinic to schedule it.",
            "action": "This result needs follow-up action from your doctor. Please contact the clinic promptly.",
            "unreviewed": "Your doctor has not reviewed this result yet. Please wait for doctor review or contact the clinic.",
        },
    },
}


@dataclass
class ExplainedLab:
    test_name: str
    value: float
    unit: str
    range_text: str
    range_status: str
    doctor_flag: str
    explanation: str


def explain_lab_result(lab: LabResult, language: str) -> ExplainedLab:
    """Format a verified lab result using fixed DB slots and strict doctor_flag rules."""
    lang = language if language in LAB_STRINGS else "en"
    strings = LAB_STRINGS[lang]

    if lab.ref_range_low is not None and lab.ref_range_high is not None:
        range_text = f"{lab.ref_range_low} - {lab.ref_range_high} {lab.unit}"
        is_out = lab.value < lab.ref_range_low or lab.value > lab.ref_range_high
        range_status = strings["out_of_range"] if is_out else strings["within_range"]
    else:
        range_text = strings["range_missing"]
        range_status = strings["range_missing"]

    flag = lab.doctor_flag if lab.doctor_flag in strings["flags"] else "unreviewed"
    explanation = strings["flags"][flag]

    return ExplainedLab(
        test_name=lab.test_name,
        value=lab.value,
        unit=lab.unit,
        range_text=range_text,
        range_status=range_status,
        doctor_flag=flag,
        explanation=explanation,
    )


def get_patient_lab_explanations(
    db: Session, patient_id: int, language: str
) -> list[ExplainedLab]:
    """Return explained lab results strictly for verified visits and confirmed labs of this patient."""
    labs = (
        db.query(LabResult)
        .join(Visit, LabResult.visit_id == Visit.id)
        .filter(
            Visit.patient_id == patient_id,
            Visit.verification_status == "verified",
            LabResult.verified_at.is_not(None),
        )
        .order_by(LabResult.id.asc())
        .all()
    )
    return [explain_lab_result(lab, language) for lab in labs]


def get_patient_test_instructions(db: Session, patient_id: int) -> list[TestInstruction]:
    """Return fasting and test preparation instructions for verified visits of this patient."""
    return (
        db.query(TestInstruction)
        .join(Visit, TestInstruction.visit_id == Visit.id)
        .filter(
            Visit.patient_id == patient_id,
            Visit.verification_status == "verified",
        )
        .order_by(TestInstruction.id.asc())
        .all()
    )

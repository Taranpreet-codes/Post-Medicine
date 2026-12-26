from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Protocol

from app.config import get_settings


@dataclass
class ExtractionResult:
    """Structured output from prescription photo extraction."""

    extracted: dict = field(default_factory=dict)
    unclear_fields: list[str] = field(default_factory=list)
    error: str | None = None


class PrescriptionExtractor(Protocol):
    """Interface for prescription photo extraction."""

    def extract(self, image_path: Path, content_type: str) -> ExtractionResult:
        """Extract prescription fields from an image file."""
        ...


class FakePrescriptionExtractor:
    """Offline deterministic extractor for tests and local dev without an API key."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    def extract(self, image_path: Path, content_type: str) -> ExtractionResult:
        if self.fail:
            return ExtractionResult(
                extracted={},
                unclear_fields=[],
                error="Simulated extraction failure; please enter details manually.",
            )
        return ExtractionResult(
            extracted={
                "chief_complaint": "Follow-up for Type 2 Diabetes and Hypertension",
                "follow_up_date": "2027-01-10",
                "diagnoses": [{"name": "Type 2 Diabetes Mellitus", "notes": "Fake extracted"}],
                "medications": [
                    {
                        "name": "Metformin",
                        "dose": "500 mg",
                        "timing": "Morning and Night",
                        "food_relation": "after_food",
                        "duration": "30 days",
                    }
                ],
                "test_instructions": [
                    {
                        "test_name": "Fasting Blood Sugar",
                        "instruction_text": "Fast for 8-10 hours overnight before blood draw.",
                    }
                ],
            },
            unclear_fields=["medications[0].duration"],
            error=None,
        )


class GeminiPrescriptionExtractor:
    """Gemini-backed prescription extractor; degrades gracefully on errors or missing key."""

    def extract(self, image_path: Path, content_type: str) -> ExtractionResult:
        settings = get_settings()
        if not settings.gemini_api_key or settings.gemini_api_key == "your-gemini-api-key-here":
            return ExtractionResult(
                extracted={},
                unclear_fields=[],
                error="No GEMINI_API_KEY configured. Please enter prescription details manually.",
            )

        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=settings.gemini_api_key)
            image_bytes = image_path.read_bytes()
            prompt = (
                "Extract structured prescription fields as JSON with keys: "
                "chief_complaint (string or null), follow_up_date (YYYY-MM-DD or null), "
                "diagnoses (list of {name, notes}), medications (list of {name, dose, timing, "
                "food_relation: empty_stomach|after_food|with_food|before_food|unspecified, duration}), "
                "test_instructions (list of {test_name, instruction_text}), and "
                "unclear_fields (list of field paths that are illegible or uncertain). "
                "Return valid JSON only."
            )
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type=content_type),
                    prompt,
                ],
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            payload = json.loads(response.text or "{}")
            unclear = payload.pop("unclear_fields", [])
            return ExtractionResult(extracted=payload, unclear_fields=unclear, error=None)
        except Exception as exc:  # noqa: BLE001
            return ExtractionResult(
                extracted={},
                unclear_fields=[],
                error=f"Extraction failed ({type(exc).__name__}). Please enter details manually.",
            )


def get_extractor() -> PrescriptionExtractor:
    """Return Gemini extractor when API key is configured, otherwise safe manual fallback."""
    return GeminiPrescriptionExtractor()

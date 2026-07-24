"""Public model-layer API + provider dispatch.

This is the seam the whole app is built around. Callers import these two
functions and never learn which provider answered.
"""
from __future__ import annotations

from ..config import settings
from .schemas import RiskResult, VisionFindings


def analyze_wound_photo(image_bytes: bytes) -> VisionFindings:
    """Vision layer: read a wound photo, return structured findings."""
    provider = settings.model_provider.lower()
    if provider == "ollama":
        from . import ollama as backend
    elif provider == "bedrock":
        from . import bedrock as backend
    else:
        from . import mock as backend
    return backend.analyze_wound_photo(image_bytes)


def synthesize_risk(vision: VisionFindings, symptoms: dict) -> RiskResult:
    """Reasoning layer: combine vision findings + symptom form into a risk
    assessment with rationale, patient message, and nurse summary."""
    provider = settings.model_provider.lower()
    if provider == "ollama":
        from . import ollama as backend
    elif provider == "bedrock":
        from . import bedrock as backend
    else:
        from . import mock as backend
    return backend.synthesize_risk(vision, symptoms)


def ask_question(patient_context: dict, question: str) -> str:
    """Free-text Q&A: answer a patient's question about their recovery,
    grounded in their own check-in history. Plain-language only -- no
    diagnosis, no risk-level authority (that stays in risk.py regardless of
    what this call returns)."""
    provider = settings.model_provider.lower()
    if provider == "ollama":
        from . import ollama as backend
    elif provider == "bedrock":
        from . import bedrock as backend
    else:
        from . import mock as backend
    return backend.ask_question(patient_context, question)

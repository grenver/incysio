"""Public model-layer API + provider dispatch.

This is the seam the whole app is built around. Callers import these two
functions and never learn which provider answered.
"""
from __future__ import annotations

from ..config import settings
from .schemas import AskResult, ClinicianNoteResult, RiskResult, VisionFindings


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


def ask_question(patient_context: dict, question: str) -> AskResult:
    """Free-text Q&A: answer a patient's question about their recovery,
    grounded in their own check-in history *and* their discharge
    instructions (direct context injection -- see providers for why this
    isn't a vector-DB RAG setup). Plain-language only -- no diagnosis, no
    risk-level authority (that stays in risk.py regardless of what this call
    returns). concern_flag is the LLM's own read of whether the question
    itself needs a nurse's eyes; the caller (main.py) is what actually acts
    on it, deterministically -- this function never notifies anyone itself."""
    provider = settings.model_provider.lower()
    if provider == "ollama":
        from . import ollama as backend
    elif provider == "bedrock":
        from . import bedrock as backend
    else:
        from . import mock as backend
    return backend.ask_question(patient_context, question)


def draft_clinician_note(patient_context: dict, checkin: dict) -> ClinicianNoteResult:
    """Draft a short SOAP-style note a nurse can hand to the attending
    doctor, reusing data already captured by the check-in (vision findings,
    symptoms, risk level/rationale) -- net-new AI Utilization surface area,
    no new subsystem. A nurse reviews/edits before it's actually sent;
    nothing here is persisted or transmitted on its own."""
    provider = settings.model_provider.lower()
    if provider == "ollama":
        from . import ollama as backend
    elif provider == "bedrock":
        from . import bedrock as backend
    else:
        from . import mock as backend
    return backend.draft_clinician_note(patient_context, checkin)

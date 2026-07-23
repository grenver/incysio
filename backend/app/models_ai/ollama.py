"""Ollama provider: local open-weight models via HTTP at OLLAMA_BASE_URL.

- analyze_wound_photo: sends the photo to a vision model and asks for JSON
  matching the VisionFindings contract.
- synthesize_risk: the low/medium/high decision still comes from the shared
  deterministic risk engine (patient safety -- no hallucinated risk levels);
  the LLM only writes the rationale + patient/nurse messages.

Every model call is wrapped so a failure degrades to a safe deterministic
result rather than breaking the check-in flow.
"""
from __future__ import annotations

import base64
import json

import httpx

from ..config import settings
from ..risk import score_risk
from . import mock
from .schemas import RiskResult, VisionFindings

_TIMEOUT = httpx.Timeout(120.0)

_VISION_PROMPT = """You are a wound-care vision assistant. Look at this post-surgical \
incision photo and return ONLY a JSON object with these exact keys:
{
  "redness": "none|mild|moderate|severe",
  "redness_spreading": true/false,
  "swelling": "none|mild|moderate|severe",
  "discharge": "none|serous|purulent",
  "wound_edge_separation": true/false,
  "confidence": 0.0-1.0,
  "observations": "one short clinical sentence"
}
Do not add commentary. If the image is unclear, lower the confidence."""

_LANGUAGE_PROMPT = """You are a post-op recovery assistant. Given the wound findings, \
the patient's reported symptoms, and a pre-computed risk level, write patient- and \
nurse-facing text. Return ONLY JSON with keys:
{
  "rationale": "1-2 sentences, clinician-facing, why this risk level fits the findings",
  "patient_message": "plain-language guidance for the patient, warm and clear, no jargon",
  "nurse_summary": "concise triage summary for a nurse dashboard"
}
Do NOT change the risk level -- it is already decided. Match the tone to the level."""


def _chat(model: str, prompt: str, images: list[str] | None = None) -> str:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt, **({"images": images} if images else {})}],
        "stream": False,
        "format": "json",
    }
    resp = httpx.post(f"{settings.ollama_base_url}/api/chat", json=payload, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()["message"]["content"]


def analyze_wound_photo(image_bytes: bytes) -> VisionFindings:
    if not image_bytes:
        return VisionFindings(confidence=0.0, observations="No image provided.")
    try:
        b64 = base64.b64encode(image_bytes).decode("ascii")
        raw = _chat(settings.ollama_vision_model, _VISION_PROMPT, images=[b64])
        data = json.loads(raw)
        return VisionFindings.from_dict(data)
    except Exception as exc:  # noqa: BLE001 -- degrade gracefully, never break check-in
        # Fall back to the mock read so the flow still completes.
        findings = mock.analyze_wound_photo(image_bytes)
        findings.observations = f"[ollama vision unavailable: {exc}] " + findings.observations
        return findings


def synthesize_risk(vision: VisionFindings, symptoms: dict) -> RiskResult:
    # Decision is deterministic and identical to every other provider.
    level, score, flags = score_risk(vision, symptoms)

    context = {
        "risk_level": level,
        "risk_score": score,
        "triggered_flags": flags,
        "vision_findings": vision.to_dict(),
        "reported_symptoms": symptoms,
    }
    prompt = _LANGUAGE_PROMPT + "\n\nDATA:\n" + json.dumps(context, indent=2)

    try:
        raw = _chat(settings.ollama_reasoning_model, prompt)
        data = json.loads(raw)
        return RiskResult(
            risk_level=level,
            risk_score=score,
            rationale=data.get("rationale", ""),
            patient_message=data.get("patient_message", ""),
            nurse_summary=data.get("nurse_summary", ""),
            triggered_flags=flags,
        )
    except Exception as exc:  # noqa: BLE001 -- degrade to deterministic templates
        result = mock.synthesize_risk(vision, symptoms)
        result.rationale = f"[ollama reasoning unavailable: {exc}] " + result.rationale
        return result

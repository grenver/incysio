"""Mock provider: deterministic, no external dependencies.

Lets the entire check-in -> risk -> dashboard flow run and demo today, with
zero Ollama/GPU/cloud dependency. Same input always yields the same output.

- analyze_wound_photo: derives plausible findings from a hash of the image
  bytes, so different photos give different (but stable) reads.
- synthesize_risk: uses the shared deterministic risk engine for the decision,
  then fills in templated natural-language text. When MODEL_PROVIDER=ollama,
  the real LLM writes this text instead -- the risk decision stays identical.
"""
from __future__ import annotations

import hashlib

from ..risk import score_risk
from .schemas import RiskResult, VisionFindings

# A few realistic finding profiles the mock rotates through by image hash.
_PROFILES: list[VisionFindings] = [
    VisionFindings(redness="mild", swelling="mild", discharge="none",
                   confidence=0.88, observations="Incision clean and approximated; mild expected redness at edges."),
    VisionFindings(redness="moderate", redness_spreading=True, swelling="moderate",
                   discharge="serous", confidence=0.81,
                   observations="Redness extends beyond incision margin; thin clear-yellow drainage noted."),
    VisionFindings(redness="severe", redness_spreading=True, swelling="moderate",
                   discharge="purulent", wound_edge_separation=False, confidence=0.86,
                   observations="Marked erythema with cloudy purulent drainage; concerning for infection."),
    VisionFindings(redness="mild", swelling="none", discharge="none",
                   confidence=0.40, observations="Image blurry / poorly lit; read is low-confidence."),
]


def analyze_wound_photo(image_bytes: bytes) -> VisionFindings:
    if not image_bytes:
        return VisionFindings(confidence=0.0, observations="No image provided.")
    digest = hashlib.sha256(image_bytes).digest()
    idx = digest[0] % len(_PROFILES)
    return _PROFILES[idx]


def synthesize_risk(vision: VisionFindings, symptoms: dict) -> RiskResult:
    level, score, flags = score_risk(vision, symptoms)

    if level == "high":
        patient_message = (
            "Based on today's check-in, we'd like a member of your care team to review "
            "your incision. Please don't wait -- contact your surgical clinic now, and if "
            "you develop worsening pain, spreading redness, fever, or feel very unwell, "
            "seek urgent care."
        )
    elif level == "medium":
        patient_message = (
            "Thanks for checking in. A couple of things we noticed are worth keeping an eye "
            "on. A nurse will review your photo. Keep the area clean and dry, take your "
            "temperature twice today, and check in again tomorrow -- or sooner if things "
            "get worse."
        )
    else:
        patient_message = (
            "Your incision looks like it's healing as expected. Keep the area clean and dry, "
            "stay on top of your pain medication as prescribed, and check in again tomorrow. "
            "Reach out any time if something changes."
        )

    flag_text = "; ".join(flags) if flags else "no significant findings"
    rationale = (
        f"Computed risk {level.upper()} (score {score}/100). Contributing findings: {flag_text}. "
        f"Vision confidence {vision.confidence:.2f}."
    )
    nurse_summary = (
        f"{level.upper()} risk (score {score}). Vision: redness={vision.redness}"
        f"{'/spreading' if vision.redness_spreading else ''}, swelling={vision.swelling}, "
        f"discharge={vision.discharge}"
        f"{', dehiscence' if vision.wound_edge_separation else ''}. "
        f"Flags: {flag_text}. Observation: {vision.observations}"
    )

    return RiskResult(
        risk_level=level,
        risk_score=score,
        rationale=rationale,
        patient_message=patient_message,
        nurse_summary=nurse_summary,
        triggered_flags=flags,
    )

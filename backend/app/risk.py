"""Deterministic risk-escalation engine.

DESIGN DECISION (worth stating in the AI Usage Disclosure slide):
The *escalation decision itself* is made by an explicit, auditable rule engine
-- NOT freely by the LLM. This is deliberate for a patient-safety context:
a hallucinated risk level is a clinical hazard. The AI models do what they are
good at (extracting structured findings from a photo, and writing natural
language), while the low/medium/high decision is transparent, testable, and
identical every run for the same inputs.

Each rule contributes points toward a 0-100 score. The score maps to a level,
and any single "red-flag" rule can force an escalation on its own.

------------------------------------------------------------------------------
ESCALATION THRESHOLDS
------------------------------------------------------------------------------
Score bands (baseline):        low 0-29 | medium 30-59 | high 60-100

Hard red flags (force >= HIGH, regardless of score):
  - Purulent discharge (pus) seen in photo
  - Wound edge separation / dehiscence seen in photo
  - Fever >= 38.5 C reported

Hard amber flags (force >= MEDIUM):
  - Redness actively spreading (photo or patient-reported)
  - Fever 38.0-38.4 C
  - Pain level >= 7 / 10
  - Any serous discharge + moderate-or-worse redness
  - Foul-smelling discharge reported (classic sign of anaerobic/necrotic
    infection -- treated as a stronger signal than generic discharge_reported,
    but patient-reported rather than photo-confirmed, so it forces MEDIUM
    rather than HIGH the way vision-confirmed purulent discharge does)

Modest, non-forcing signals:
  - Warmth reported around the incision (real but nonspecific -- some warmth
    is normal early post-op, so it adds points without independently
    escalating the level)

Low-confidence guard:
  - If vision confidence < 0.45 AND computed level is "low", bump to "medium"
    so a nurse eyeballs an unreliable read rather than auto-reassuring.
------------------------------------------------------------------------------
"""
from __future__ import annotations

from .models_ai.schemas import RiskLevel, VisionFindings

_SEVERITY_POINTS = {"none": 0, "mild": 8, "moderate": 20, "severe": 35}
_DISCHARGE_POINTS = {"none": 0, "serous": 12, "purulent": 45}


def _fever_c(symptoms: dict) -> float | None:
    val = symptoms.get("fever_c")
    try:
        return float(val) if val is not None else None
    except (TypeError, ValueError):
        return None


def score_risk(vision: VisionFindings, symptoms: dict) -> tuple[RiskLevel, int, list[str]]:
    """Return (risk_level, risk_score 0-100, triggered_flags)."""
    score = 0
    flags: list[str] = []
    force_high = False
    force_medium = False

    # --- Vision-derived signals ---
    score += _SEVERITY_POINTS.get(vision.redness, 0)
    if vision.redness in ("moderate", "severe"):
        flags.append(f"{vision.redness} redness")

    score += _SEVERITY_POINTS.get(vision.swelling, 0)
    if vision.swelling in ("moderate", "severe"):
        flags.append(f"{vision.swelling} swelling")

    score += _DISCHARGE_POINTS.get(vision.discharge, 0)
    if vision.discharge == "purulent":
        flags.append("purulent discharge (pus) in photo")
        force_high = True
    elif vision.discharge == "serous" and vision.redness in ("moderate", "severe"):
        flags.append("serous discharge with significant redness")
        force_medium = True

    if vision.wound_edge_separation:
        score += 30
        flags.append("wound edge separation / dehiscence")
        force_high = True

    if vision.redness_spreading:
        score += 20
        flags.append("redness spreading (vision)")
        force_medium = True

    # --- Patient-reported symptoms ---
    pain = symptoms.get("pain_level")
    try:
        pain = int(pain) if pain is not None else 0
    except (TypeError, ValueError):
        pain = 0
    if pain >= 7:
        score += 18
        flags.append(f"high pain ({pain}/10)")
        force_medium = True
    elif pain >= 4:
        score += 8

    fever = _fever_c(symptoms)
    if fever is not None:
        if fever >= 38.5:
            score += 30
            flags.append(f"fever {fever:.1f} C")
            force_high = True
        elif fever >= 38.0:
            score += 18
            flags.append(f"low-grade fever {fever:.1f} C")
            force_medium = True

    if symptoms.get("redness_spreading_reported"):
        score += 12
        flags.append("patient reports spreading redness")
        force_medium = True

    if symptoms.get("discharge_reported"):
        score += 8
        flags.append("patient reports discharge")

    if symptoms.get("warmth_reported"):
        score += 8
        flags.append("patient reports warmth around incision")

    if symptoms.get("foul_odor_reported"):
        score += 20
        flags.append("patient reports foul-smelling discharge")
        force_medium = True

    score = max(0, min(100, score))

    # --- Map score to band ---
    if score >= 60:
        level: RiskLevel = "high"
    elif score >= 30:
        level = "medium"
    else:
        level = "low"

    # --- Apply hard forces ---
    if force_high:
        level = "high"
        score = max(score, 60)
    elif force_medium and level == "low":
        level = "medium"
        score = max(score, 30)

    # --- Low-confidence guard ---
    if vision.confidence < 0.45 and level == "low":
        level = "medium"
        score = max(score, 30)
        flags.append(f"low vision confidence ({vision.confidence:.2f}) -> nurse review")

    return level, score, flags

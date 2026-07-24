"""Deterministic follow-up-priority engine.

DESIGN DECISION (same philosophy as risk.py): whether to move a patient's
appointment up, and whether to recommend the ER, are decisions made by an
explicit, auditable rule engine -- NEVER by an LLM. ask_question()'s
concern_flag (see models_ai/schemas.py) is the LLM's own read of a patient's
*question*, and it only ever results in a nurse notification (see main.py) --
it is never read by this module and never sets priority or er_recommended.

Inputs are the same primitives risk.py already reads from a checkin
(vision_output dict + symptoms dict) plus the checkin's already-decided
risk_level -- no new stored fields needed; findings aren't persisted as a
flat "triggered_flags" column, so this module recomputes the handful of
signals it cares about directly from vision_output/symptoms, the same way
risk.py does.

------------------------------------------------------------------------------
FOLLOW-UP PRIORITY THRESHOLDS
------------------------------------------------------------------------------
Priority is "normal" unless bumped to "high" by one of:

  1. The most recent check-in's risk_level is already "high".

  2. A qualifying pair of signals appears across the last 2 check-ins --
     each signal can come from either check-in, not necessarily the same
     one. This catches a two-visit pattern that individually stayed under
     the "high" bar (e.g. a low-grade fever on Monday, then purulent
     discharge on Wednesday) but is concerning in combination:
       - fever (>=38.0 C) AND purulent discharge
       - fever (>=38.0 C) AND wound dehiscence
       - purulent discharge AND wound dehiscence
       - fever (>=38.0 C) AND spreading redness (photo or patient-reported)

     (Note: any ONE of purulent discharge, dehiscence, or fever >=38.5 C
     already forces risk_level to "high" on its own via risk.py, so rule 2's
     new coverage is specifically the *cross-visit* pattern -- two different
     signals each below the single-checkin "high" bar on their own.)

er_recommended is a separate, much narrower flag -- the most safety-sensitive
one in the app, so it requires all three of the following true within a
SINGLE check-in (deliberately not spread across visits, unlike rule 2 above --
same-day co-occurrence is a materially stronger signal):
  - wound dehiscence, AND
  - fever >= 38.5 C, AND
  - severe pain (>=8/10)

These exact thresholds were authored for this feature and have not been
clinically reviewed -- treat them as a documented starting point for the
team to sign off on or adjust, especially er_recommended.
------------------------------------------------------------------------------
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class FollowupPriority:
    """Output of compute_followup_priority()."""

    priority: str = "normal"          # "normal" | "high"
    er_recommended: bool = False
    reasons: list[str] = field(default_factory=list)


def _fever_c(symptoms: dict) -> float | None:
    val = symptoms.get("fever_c")
    try:
        return float(val) if val is not None else None
    except (TypeError, ValueError):
        return None


def _pain_level(symptoms: dict) -> int:
    val = symptoms.get("pain_level")
    try:
        return int(val) if val is not None else 0
    except (TypeError, ValueError):
        return 0


def _signals(checkin: dict) -> dict:
    """Recompute the handful of binary signals this module cares about from
    a checkin's vision_output + symptoms, same primitives risk.py reads."""
    vision = checkin.get("vision_output") or {}
    symptoms = checkin.get("symptoms") or {}
    fever = _fever_c(symptoms)
    return {
        "fever": fever is not None and fever >= 38.0,
        "fever_high": fever is not None and fever >= 38.5,
        "purulent": vision.get("discharge") == "purulent",
        "dehiscence": bool(vision.get("wound_edge_separation")),
        "spreading_redness": bool(vision.get("redness_spreading"))
        or bool(symptoms.get("redness_spreading_reported")),
        "severe_pain": _pain_level(symptoms) >= 8,
    }


_QUALIFYING_PAIRS = [
    ("fever", "purulent", "Fever + purulent discharge across the last 2 check-ins"),
    ("fever", "dehiscence", "Fever + wound dehiscence across the last 2 check-ins"),
    ("purulent", "dehiscence", "Purulent discharge + wound dehiscence across the last 2 check-ins"),
    ("fever", "spreading_redness", "Fever + spreading redness across the last 2 check-ins"),
]


def compute_followup_priority(recent_checkins: list[dict]) -> FollowupPriority:
    """recent_checkins: the patient's check-ins, oldest first (same ordering
    Patient.checkins/the checkins endpoint already use), each a dict with at
    least `risk_level`, `vision_output`, and `symptoms` keys. Only the last 2
    are considered for the cross-visit rules; only the single most recent for
    the risk_level rule; er_recommended only ever looks at one checkin at a
    time (never combines across visits)."""
    reasons: list[str] = []
    priority = "normal"
    er_recommended = False

    if not recent_checkins:
        return FollowupPriority()

    latest = recent_checkins[-1]
    if latest.get("risk_level") == "high":
        priority = "high"
        reasons.append("Most recent check-in's risk level is HIGH")

    last_two = recent_checkins[-2:]
    union = {"fever": False, "purulent": False, "dehiscence": False, "spreading_redness": False}
    for c in last_two:
        s = _signals(c)
        for key in union:
            union[key] = union[key] or s[key]

    for a, b, message in _QUALIFYING_PAIRS:
        if union[a] and union[b]:
            priority = "high"
            reasons.append(message)

    for c in recent_checkins:
        s = _signals(c)
        if s["dehiscence"] and s["fever_high"] and s["severe_pain"]:
            er_recommended = True
            priority = "high"
            reasons.append(
                "Same check-in: dehiscence + fever >=38.5 C + severe pain (>=8/10) -- ER recommended"
            )

    return FollowupPriority(priority=priority, er_recommended=er_recommended, reasons=reasons)

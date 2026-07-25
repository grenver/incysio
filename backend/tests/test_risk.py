"""Unit tests for the deterministic risk-escalation engine (app/risk.py).

Covers every band and every documented force rule (see risk.py docstring),
plus the 5 seeded patient scenarios from app/seed.py as regression cases --
if these ever disagree with score_risk(), either the engine or the demo
data has drifted and someone needs to look.
"""
from __future__ import annotations

from app.models_ai.schemas import VisionFindings
from app.risk import score_risk


def _vision(**kwargs) -> VisionFindings:
    return VisionFindings(confidence=0.9, **kwargs)


def _assert_score_level_agree(level, score):
    """Score and level must always agree on band (regression for the force-rule
    mismatch bug where force_high/force_medium overrode level without flooring
    score, producing e.g. score=35, level='high')."""
    if level == "high":
        assert score >= 60, f"level=high but score={score} < 60"
    elif level == "medium":
        assert score >= 30, f"level=medium but score={score} < 30"


# --- Score bands (no force rules triggered) ---------------------------------

def test_low_band_no_findings():
    level, score, flags = score_risk(_vision(), {})
    assert level == "low"
    assert score < 30
    assert flags == []


def test_medium_band_from_score_alone():
    # moderate redness (20) + moderate swelling (20) = 40 -> medium, no force rule.
    level, score, _flags = score_risk(_vision(redness="moderate", swelling="moderate"), {})
    assert level == "medium"
    assert 30 <= score < 60


def test_high_band_from_score_alone():
    # severe redness (35) + severe swelling (35) + moderate pain (8) = 78 -> high.
    level, score, _flags = score_risk(
        _vision(redness="severe", swelling="severe"), {"pain_level": 5}
    )
    assert level == "high"
    assert score >= 60


# --- Hard red flags: force HIGH regardless of score --------------------------

def test_purulent_discharge_forces_high():
    level, _, flags = score_risk(_vision(discharge="purulent"), {})
    assert level == "high"
    assert any("purulent" in f for f in flags)


def test_dehiscence_forces_high():
    level, _, flags = score_risk(_vision(wound_edge_separation=True), {})
    assert level == "high"
    assert any("dehiscence" in f for f in flags)


def test_high_fever_forces_high():
    level, _, flags = score_risk(_vision(), {"fever_c": 38.5})
    assert level == "high"
    assert any("fever" in f for f in flags)


def test_fever_just_below_high_threshold_does_not_force_high():
    level, _, _ = score_risk(_vision(), {"fever_c": 38.4})
    assert level != "high"


# --- Hard amber flags: force >= MEDIUM ---------------------------------------

def test_spreading_redness_forces_medium():
    level, _, flags = score_risk(_vision(redness_spreading=True), {})
    assert level in ("medium", "high")
    assert any("spreading" in f for f in flags)


def test_low_grade_fever_forces_medium():
    level, _, flags = score_risk(_vision(), {"fever_c": 38.0})
    assert level in ("medium", "high")
    assert any("fever" in f for f in flags)


def test_high_pain_forces_medium():
    level, _, flags = score_risk(_vision(), {"pain_level": 7})
    assert level in ("medium", "high")
    assert any("pain" in f for f in flags)


def test_pain_just_below_threshold_does_not_force_medium():
    level, _, flags = score_risk(_vision(), {"pain_level": 6})
    assert level == "low"
    assert not any("pain" in f for f in flags)


def test_serous_discharge_with_significant_redness_forces_medium():
    level, _, flags = score_risk(_vision(discharge="serous", redness="moderate"), {})
    assert level in ("medium", "high")
    assert any("serous discharge" in f for f in flags)


def test_serous_discharge_with_mild_redness_does_not_force_medium():
    # serous discharge alone (mild redness) shouldn't trip the amber force rule.
    _level, _, flags = score_risk(_vision(discharge="serous", redness="mild"), {})
    assert not any("serous discharge with significant redness" in f for f in flags)


# --- Warmth / foul-odor patient-reported symptoms -----------------------------

def test_warmth_reported_adds_modest_points_no_force():
    level, score, flags = score_risk(_vision(), {"warmth_reported": True})
    assert level == "low"
    assert score == 8
    assert any("warmth" in f for f in flags)


def test_foul_odor_reported_forces_medium():
    level, score, flags = score_risk(_vision(), {"foul_odor_reported": True})
    assert level == "medium"
    assert score >= 30
    assert any("foul-smelling" in f for f in flags)


def test_foul_odor_does_not_force_high_alone():
    level, _, _ = score_risk(_vision(), {"foul_odor_reported": True})
    assert level != "high"


def test_foul_odor_combines_with_other_signals():
    level, score, flags = score_risk(
        _vision(redness="moderate"), {"foul_odor_reported": True, "pain_level": 5}
    )
    assert level in ("medium", "high")
    assert any("foul-smelling" in f for f in flags)
    _assert_score_level_agree(level, score)


# --- Low-confidence guard -----------------------------------------------------

def test_low_confidence_bumps_low_to_medium():
    vision = VisionFindings(confidence=0.3)
    level, _, flags = score_risk(vision, {})
    assert level == "medium"
    assert any("low vision confidence" in f for f in flags)


def test_low_confidence_does_not_downgrade_an_already_higher_level():
    vision = VisionFindings(confidence=0.3, discharge="purulent")
    level, _, _ = score_risk(vision, {})
    assert level == "high"


def test_sufficient_confidence_does_not_trigger_guard():
    vision = VisionFindings(confidence=0.45)
    level, _, flags = score_risk(vision, {})
    assert level == "low"
    assert not any("low vision confidence" in f for f in flags)


# --- Regression cases from the 5 seeded demo patients (app/seed.py) ---------

def test_seed_maria_chen_healing_well_stays_low():
    vision = VisionFindings(redness="none", swelling="none", confidence=0.93)
    level, _, _ = score_risk(vision, {"pain_level": 2, "fever_c": 36.7})
    assert level == "low"


def test_seed_james_okoro_mild_serous_stays_low_or_medium():
    vision = VisionFindings(
        redness="mild", swelling="mild", discharge="serous", confidence=0.84
    )
    level, _, _ = score_risk(
        vision, {"pain_level": 5, "fever_c": 37.4, "discharge_reported": True}
    )
    assert level in ("low", "medium")


def test_seed_priya_patel_day1_is_low():
    vision = VisionFindings(redness="mild", swelling="mild", confidence=0.88)
    level, _, _ = score_risk(vision, {"pain_level": 4, "fever_c": 37.1})
    assert level == "low"


def test_seed_priya_patel_day2_escalates_to_medium():
    vision = VisionFindings(
        redness="moderate", redness_spreading=True, swelling="moderate",
        discharge="serous", confidence=0.83,
    )
    level, _, _ = score_risk(
        vision,
        {"pain_level": 6, "fever_c": 37.9, "redness_spreading_reported": True,
         "discharge_reported": True},
    )
    assert level in ("medium", "high")


def test_seed_priya_patel_day3_is_high():
    vision = VisionFindings(
        redness="severe", redness_spreading=True, swelling="moderate",
        discharge="purulent", confidence=0.87,
    )
    level, _, flags = score_risk(
        vision,
        {"pain_level": 8, "fever_c": 38.6, "redness_spreading_reported": True,
         "discharge_reported": True},
    )
    assert level == "high"
    assert any("purulent" in f for f in flags)


def test_seed_robert_feld_dehiscence_and_fever_is_high():
    vision = VisionFindings(
        redness="moderate", swelling="moderate", wound_edge_separation=True,
        confidence=0.85,
    )
    level, _, flags = score_risk(vision, {"pain_level": 7, "fever_c": 38.7})
    assert level == "high"
    assert any("dehiscence" in f for f in flags)
    assert any("fever" in f for f in flags)


def test_seed_aisha_khan_low_confidence_bumps_to_medium():
    vision = VisionFindings(redness="mild", swelling="none", confidence=0.38)
    level, _, flags = score_risk(vision, {"pain_level": 3, "fever_c": 37.0})
    assert level == "medium"
    assert any("low vision confidence" in f for f in flags)


# --- Score is always clamped and deterministic --------------------------------

def test_score_is_clamped_to_100():
    vision = VisionFindings(
        redness="severe", swelling="severe", discharge="purulent",
        wound_edge_separation=True, redness_spreading=True, confidence=0.9,
    )
    _, score, _ = score_risk(
        vision, {"pain_level": 10, "fever_c": 40.0, "redness_spreading_reported": True,
                 "discharge_reported": True},
    )
    assert 0 <= score <= 100


def test_score_risk_is_deterministic():
    vision = _vision(redness="moderate", swelling="mild", discharge="serous")
    symptoms = {"pain_level": 5, "fever_c": 37.6}
    first = score_risk(vision, symptoms)
    second = score_risk(vision, symptoms)
    assert first == second

"""Unit tests for the deterministic follow-up-priority engine (app/followup.py).

Covers every band and every documented combination rule (see followup.py
docstring), mirroring test_risk.py's structure.
"""
from __future__ import annotations

from app.followup import compute_followup_priority


def _checkin(risk_level="low", **overrides) -> dict:
    vision = {
        "redness": "none", "redness_spreading": False, "swelling": "none",
        "discharge": "none", "wound_edge_separation": False, "confidence": 0.9,
    }
    symptoms = {"pain_level": 2, "fever_c": 37.0}
    vision.update(overrides.pop("vision", {}))
    symptoms.update(overrides.pop("symptoms", {}))
    return {"risk_level": risk_level, "vision_output": vision, "symptoms": symptoms}


# --- No check-ins / normal baseline -------------------------------------------

def test_no_checkins_is_normal_priority():
    result = compute_followup_priority([])
    assert result.priority == "normal"
    assert result.er_recommended is False
    assert result.reasons == []


def test_healthy_checkins_stay_normal_priority():
    checkins = [_checkin(), _checkin()]
    result = compute_followup_priority(checkins)
    assert result.priority == "normal"
    assert result.er_recommended is False


# --- Rule 1: latest risk_level HIGH --------------------------------------------

def test_latest_high_risk_level_bumps_priority():
    checkins = [_checkin(), _checkin(risk_level="high")]
    result = compute_followup_priority(checkins)
    assert result.priority == "high"
    assert any("risk level is HIGH" in r for r in result.reasons)


def test_earlier_high_risk_level_alone_does_not_bump_if_latest_is_low():
    # Only the MOST RECENT check-in's risk_level counts for rule 1.
    checkins = [_checkin(risk_level="high"), _checkin(risk_level="low")]
    result = compute_followup_priority(checkins)
    assert result.priority == "normal"


# --- Rule 2: qualifying pairs across the last 2 check-ins ----------------------

def test_fever_and_purulent_across_two_checkins_bumps_priority():
    checkins = [
        _checkin(risk_level="medium", symptoms={"fever_c": 38.2}),
        _checkin(risk_level="medium", vision={"discharge": "purulent"}),
    ]
    result = compute_followup_priority(checkins)
    assert result.priority == "high"
    assert any("Fever + purulent discharge" in r for r in result.reasons)


def test_fever_and_dehiscence_across_two_checkins_bumps_priority():
    checkins = [
        _checkin(risk_level="medium", vision={"wound_edge_separation": True}),
        _checkin(risk_level="medium", symptoms={"fever_c": 38.1}),
    ]
    result = compute_followup_priority(checkins)
    assert result.priority == "high"
    assert any("Fever + wound dehiscence" in r for r in result.reasons)


def test_purulent_and_dehiscence_across_two_checkins_bumps_priority():
    checkins = [
        _checkin(risk_level="medium", vision={"discharge": "purulent"}),
        _checkin(risk_level="medium", vision={"wound_edge_separation": True}),
    ]
    result = compute_followup_priority(checkins)
    assert result.priority == "high"
    assert any("Purulent discharge + wound dehiscence" in r for r in result.reasons)


def test_fever_and_spreading_redness_across_two_checkins_bumps_priority():
    checkins = [
        _checkin(risk_level="medium", symptoms={"fever_c": 38.3}),
        _checkin(risk_level="medium", vision={"redness_spreading": True}),
    ]
    result = compute_followup_priority(checkins)
    assert result.priority == "high"
    assert any("Fever + spreading redness" in r for r in result.reasons)


def test_fever_and_patient_reported_spreading_redness_counts_too():
    checkins = [
        _checkin(risk_level="medium", symptoms={"fever_c": 38.3}),
        _checkin(risk_level="medium", symptoms={"redness_spreading_reported": True}),
    ]
    result = compute_followup_priority(checkins)
    assert result.priority == "high"
    assert any("Fever + spreading redness" in r for r in result.reasons)


def test_single_isolated_signal_does_not_bump_priority():
    # Fever alone (below the ER/high-fever bar) with nothing else across the
    # last 2 check-ins shouldn't trigger rule 2 -- no qualifying pair exists.
    checkins = [_checkin(), _checkin(risk_level="medium", symptoms={"fever_c": 38.1})]
    result = compute_followup_priority(checkins)
    assert result.priority == "normal"


def test_only_last_two_checkins_considered_for_pairs():
    # Fever three check-ins ago + purulent discharge now should NOT qualify --
    # rule 2 only looks at the last 2.
    checkins = [
        _checkin(risk_level="medium", symptoms={"fever_c": 38.4}),
        _checkin(risk_level="low"),
        _checkin(risk_level="medium", vision={"discharge": "purulent"}),
    ]
    result = compute_followup_priority(checkins)
    # purulent discharge alone still forces risk_level "high" in risk.py in
    # practice, but this test's fixture deliberately keeps risk_level "medium"
    # to isolate rule 2's own last-2-only windowing from rule 1.
    assert result.priority == "normal"


# --- er_recommended: narrow, same-check-in-only --------------------------------

def test_er_recommended_requires_all_three_same_checkin():
    checkins = [
        _checkin(
            risk_level="high",
            vision={"wound_edge_separation": True},
            symptoms={"fever_c": 38.6, "pain_level": 9},
        )
    ]
    result = compute_followup_priority(checkins)
    assert result.er_recommended is True
    assert result.priority == "high"
    assert any("ER recommended" in r for r in result.reasons)


def test_er_recommended_false_when_signals_split_across_checkins():
    # Dehiscence on day 1, fever+severe pain on day 2 -- concerning (bumps
    # priority via rule 2/1) but NOT an ER same-checkin co-occurrence.
    checkins = [
        _checkin(risk_level="medium", vision={"wound_edge_separation": True}),
        _checkin(risk_level="high", symptoms={"fever_c": 38.6, "pain_level": 9}),
    ]
    result = compute_followup_priority(checkins)
    assert result.er_recommended is False
    assert result.priority == "high"  # still bumped via rule 1 (latest is high)


def test_er_recommended_false_when_pain_just_below_severe_threshold():
    checkins = [
        _checkin(
            risk_level="high",
            vision={"wound_edge_separation": True},
            symptoms={"fever_c": 38.6, "pain_level": 7},
        )
    ]
    result = compute_followup_priority(checkins)
    assert result.er_recommended is False


def test_er_recommended_false_when_fever_just_below_threshold():
    checkins = [
        _checkin(
            risk_level="high",
            vision={"wound_edge_separation": True},
            symptoms={"fever_c": 38.4, "pain_level": 9},
        )
    ]
    result = compute_followup_priority(checkins)
    assert result.er_recommended is False


def test_er_recommended_false_without_dehiscence():
    checkins = [
        _checkin(risk_level="high", symptoms={"fever_c": 38.9, "pain_level": 10})
    ]
    result = compute_followup_priority(checkins)
    assert result.er_recommended is False


# --- Determinism ----------------------------------------------------------------

def test_compute_followup_priority_is_deterministic():
    checkins = [_checkin(risk_level="medium", vision={"discharge": "purulent"})]
    first = compute_followup_priority(checkins)
    second = compute_followup_priority(checkins)
    assert first == second

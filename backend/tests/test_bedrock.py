"""Unit tests for the Bedrock provider (app/models_ai/bedrock.py).

boto3.client is never constructed for real here -- every test patches
app.models_ai.bedrock._bedrock_client so no AWS calls happen and no
credentials are required to run this suite.
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from app.models_ai import bedrock
from app.models_ai.schemas import VisionFindings
from app.risk import score_risk


def _fake_response(text: str) -> dict:
    """Shape of a real bedrock-runtime invoke_model() response: body is a
    stream-like object with .read()."""
    body = json.dumps({"content": [{"text": text}]}).encode("utf-8")
    return {"body": MagicMock(read=MagicMock(return_value=body))}


def _patched_client(invoke_return=None, invoke_side_effect=None):
    client = MagicMock()
    if invoke_side_effect is not None:
        client.invoke_model.side_effect = invoke_side_effect
    else:
        client.invoke_model.return_value = invoke_return
    return patch.object(bedrock, "_bedrock_client", return_value=client), client


# --- analyze_wound_photo ------------------------------------------------------

def test_analyze_wound_photo_no_image_returns_default_without_calling_client():
    with patch.object(bedrock, "_bedrock_client") as get_client:
        result = bedrock.analyze_wound_photo(b"")
    get_client.assert_not_called()
    assert result == VisionFindings(confidence=0.0, observations="No image provided.")


def test_analyze_wound_photo_parses_valid_json_response():
    payload = {
        "redness": "moderate",
        "redness_spreading": True,
        "swelling": "mild",
        "discharge": "serous",
        "wound_edge_separation": False,
        "confidence": 0.82,
        "observations": "Redness extending past the incision margin.",
    }
    patcher, client = _patched_client(_fake_response(json.dumps(payload)))
    with patcher:
        result = bedrock.analyze_wound_photo(b"fake-jpeg-bytes")

    assert client.invoke_model.called
    assert result.redness == "moderate"
    assert result.redness_spreading is True
    assert result.swelling == "mild"
    assert result.discharge == "serous"
    assert result.confidence == 0.82
    assert result.observations == "Redness extending past the incision margin."


def test_analyze_wound_photo_tolerates_surrounding_prose():
    payload = {"redness": "none", "confidence": 0.9, "observations": "Looks clean."}
    text = f"Sure, here is the JSON:\n{json.dumps(payload)}\nLet me know if you need more."
    patcher, _ = _patched_client(_fake_response(text))
    with patcher:
        result = bedrock.analyze_wound_photo(b"fake-jpeg-bytes")
    assert result.redness == "none"
    assert result.observations == "Looks clean."


def test_analyze_wound_photo_falls_back_to_mock_on_malformed_json():
    patcher, _ = _patched_client(_fake_response("not json at all"))
    with patcher:
        result = bedrock.analyze_wound_photo(b"fake-jpeg-bytes")
    # Must not raise, and must clearly flag the degraded read.
    assert "bedrock vision unavailable" in result.observations


def test_analyze_wound_photo_falls_back_to_mock_on_client_error():
    patcher, _ = _patched_client(invoke_side_effect=RuntimeError("throttled"))
    with patcher:
        result = bedrock.analyze_wound_photo(b"fake-jpeg-bytes")
    assert "bedrock vision unavailable" in result.observations
    assert "throttled" in result.observations


# --- synthesize_risk -----------------------------------------------------------

def test_synthesize_risk_uses_llm_text_but_deterministic_decision():
    vision = VisionFindings(discharge="purulent", confidence=0.9)  # forces "high"
    symptoms = {"pain_level": 8}
    payload = {
        "rationale": "Purulent discharge indicates likely infection.",
        "patient_message": "Please contact your care team right away.",
        "nurse_summary": "High risk: purulent discharge, high pain.",
    }
    patcher, _ = _patched_client(_fake_response(json.dumps(payload)))
    with patcher:
        result = bedrock.synthesize_risk(vision, symptoms)

    expected_level, expected_score, expected_flags = score_risk(vision, symptoms)
    assert result.risk_level == expected_level
    assert result.risk_score == expected_score
    assert result.triggered_flags == expected_flags
    assert result.rationale == payload["rationale"]
    assert result.patient_message == payload["patient_message"]
    assert result.nurse_summary == payload["nurse_summary"]


def test_synthesize_risk_falls_back_to_mock_text_on_malformed_json_but_keeps_decision():
    vision = VisionFindings(redness="mild", confidence=0.9)
    symptoms = {"pain_level": 2}
    patcher, _ = _patched_client(_fake_response("garbage, not json"))
    with patcher:
        result = bedrock.synthesize_risk(vision, symptoms)

    expected_level, expected_score, expected_flags = score_risk(vision, symptoms)
    assert result.risk_level == expected_level
    assert result.risk_score == expected_score
    assert result.triggered_flags == expected_flags
    assert "bedrock reasoning unavailable" in result.rationale


def test_synthesize_risk_decision_matches_score_risk_regardless_of_llm_failure():
    """The risk decision must never depend on whether the LLM call succeeds --
    that's the whole point of keeping it out of the LLM's hands."""
    vision = VisionFindings(
        redness="severe", redness_spreading=True, discharge="purulent",
        wound_edge_separation=True, confidence=0.9,
    )
    symptoms = {"pain_level": 9, "fever_c": 39.0}
    expected_level, expected_score, expected_flags = score_risk(vision, symptoms)

    ok_payload = {"rationale": "x", "patient_message": "y", "nurse_summary": "z"}
    ok_patcher, _ = _patched_client(_fake_response(json.dumps(ok_payload)))
    with ok_patcher:
        ok_result = bedrock.synthesize_risk(vision, symptoms)

    fail_patcher, _ = _patched_client(invoke_side_effect=RuntimeError("boom"))
    with fail_patcher:
        fail_result = bedrock.synthesize_risk(vision, symptoms)

    for result in (ok_result, fail_result):
        assert result.risk_level == expected_level
        assert result.risk_score == expected_score
        assert result.triggered_flags == expected_flags


def test_synthesize_risk_ignores_llm_supplied_risk_level():
    """Even if the model text tried to smuggle in a different risk level, the
    RiskResult keys we populate from the LLM response don't include risk_level
    -- so it's structurally impossible for the LLM to override the decision."""
    vision = VisionFindings(confidence=0.9)  # low risk
    symptoms = {}
    payload = {
        "risk_level": "high",  # should be ignored -- not read by synthesize_risk
        "rationale": "x",
        "patient_message": "y",
        "nurse_summary": "z",
    }
    patcher, _ = _patched_client(_fake_response(json.dumps(payload)))
    with patcher:
        result = bedrock.synthesize_risk(vision, symptoms)

    expected_level, _, _ = score_risk(vision, symptoms)
    assert result.risk_level == expected_level
    assert result.risk_level == "low"


# --- ask_question --------------------------------------------------------------

def test_ask_question_parses_valid_json_response():
    payload = {"answer": "A little redness at the edges is normal this soon after surgery."}
    patcher, client = _patched_client(_fake_response(json.dumps(payload)))
    context = {"procedure": "Total knee replacement", "latest_risk_level": "low"}
    with patcher:
        answer = bedrock.ask_question(context, "Is some redness normal?")
    client.invoke_model.assert_called_once()
    assert answer == payload["answer"]


def test_ask_question_falls_back_to_mock_on_client_error():
    patcher, _ = _patched_client(invoke_side_effect=RuntimeError("boom"))
    context = {"procedure": "Total knee replacement", "latest_risk_level": "low"}
    with patcher:
        answer = bedrock.ask_question(context, "Is a fever normal?")
    assert answer.startswith("[bedrock unavailable:")
    assert "fever" in answer.lower() or "temperature" in answer.lower()


def test_ask_question_falls_back_to_mock_on_empty_answer():
    patcher, _ = _patched_client(_fake_response(json.dumps({"answer": ""})))
    context = {"procedure": "Total knee replacement", "latest_risk_level": "low"}
    with patcher:
        answer = bedrock.ask_question(context, "Is some redness normal?")
    assert answer.startswith("[bedrock unavailable:")

"""Unit tests for the Ollama provider (app/models_ai/ollama.py).

httpx.post is mocked so no local Ollama server is required to run this
suite -- it verifies the request/response wiring and fallback behavior
against the *current* schemas and dependency versions, catching drift
even when no Ollama server is available to test against live.

This does NOT replace running against a real Ollama server before a demo --
see README.md "Running with real local models (Ollama)" for that.
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from app.models_ai import ollama
from app.models_ai.schemas import VisionFindings
from app.risk import score_risk


def _fake_httpx_response(content: str) -> MagicMock:
    resp = MagicMock()
    resp.json.return_value = {"message": {"content": content}}
    resp.raise_for_status.return_value = None
    return resp


# --- analyze_wound_photo ------------------------------------------------------

def test_analyze_wound_photo_no_image_returns_default_without_calling_ollama():
    with patch.object(ollama.httpx, "post") as post:
        result = ollama.analyze_wound_photo(b"")
    post.assert_not_called()
    assert result == VisionFindings(confidence=0.0, observations="No image provided.")


def test_analyze_wound_photo_parses_valid_json_response():
    payload = {
        "redness": "severe",
        "redness_spreading": True,
        "swelling": "moderate",
        "discharge": "purulent",
        "wound_edge_separation": False,
        "confidence": 0.86,
        "observations": "Marked erythema with cloudy drainage.",
    }
    with patch.object(ollama.httpx, "post", return_value=_fake_httpx_response(json.dumps(payload))) as post:
        result = ollama.analyze_wound_photo(b"fake-image-bytes")

    assert post.called
    call_kwargs = post.call_args
    assert call_kwargs.args[0] == f"{ollama.settings.ollama_base_url}/api/chat"
    assert result.redness == "severe"
    assert result.discharge == "purulent"
    assert result.confidence == 0.86


def test_analyze_wound_photo_falls_back_to_mock_on_malformed_json():
    with patch.object(ollama.httpx, "post", return_value=_fake_httpx_response("not json")):
        result = ollama.analyze_wound_photo(b"fake-image-bytes")
    assert "ollama vision unavailable" in result.observations


def test_analyze_wound_photo_falls_back_to_mock_on_connection_error():
    with patch.object(ollama.httpx, "post", side_effect=ollama.httpx.ConnectError("refused")):
        result = ollama.analyze_wound_photo(b"fake-image-bytes")
    assert "ollama vision unavailable" in result.observations


# --- synthesize_risk -----------------------------------------------------------

def test_synthesize_risk_uses_llm_text_but_deterministic_decision():
    vision = VisionFindings(wound_edge_separation=True, confidence=0.9)  # forces "high"
    symptoms = {"pain_level": 7, "fever_c": 38.7}
    payload = {
        "rationale": "Dehiscence noted, requires urgent review.",
        "patient_message": "Please contact your care team now.",
        "nurse_summary": "High risk: wound dehiscence, fever.",
    }
    with patch.object(ollama.httpx, "post", return_value=_fake_httpx_response(json.dumps(payload))):
        result = ollama.synthesize_risk(vision, symptoms)

    expected_level, expected_score, expected_flags = score_risk(vision, symptoms)
    assert result.risk_level == expected_level
    assert result.risk_score == expected_score
    assert result.triggered_flags == expected_flags
    assert result.rationale == payload["rationale"]


def test_synthesize_risk_falls_back_to_mock_text_but_keeps_deterministic_decision():
    vision = VisionFindings(redness="mild", confidence=0.9)
    symptoms = {"pain_level": 2}
    with patch.object(ollama.httpx, "post", side_effect=ollama.httpx.ConnectError("refused")):
        result = ollama.synthesize_risk(vision, symptoms)

    expected_level, expected_score, expected_flags = score_risk(vision, symptoms)
    assert result.risk_level == expected_level
    assert result.risk_score == expected_score
    assert result.triggered_flags == expected_flags
    assert "ollama reasoning unavailable" in result.rationale


# --- ask_question ----------------------------------------------------------------

def test_ask_question_parses_valid_json_response():
    payload = {
        "answer": "That level of soreness is typical this early in recovery.",
        "concern_flag": False,
        "concern_reason": "",
    }
    context = {"procedure": "Laparoscopic appendectomy", "latest_risk_level": "low"}
    with patch.object(ollama.httpx, "post", return_value=_fake_httpx_response(json.dumps(payload))):
        result = ollama.ask_question(context, "Is this much pain normal?")
    assert result.answer == payload["answer"]
    assert result.concern_flag is False


def test_ask_question_parses_concern_flag_from_llm():
    payload = {
        "answer": "Please contact your care team right away.",
        "concern_flag": True,
        "concern_reason": "Patient describes difficulty breathing.",
    }
    context = {"procedure": "Total knee replacement", "latest_risk_level": "low"}
    with patch.object(ollama.httpx, "post", return_value=_fake_httpx_response(json.dumps(payload))):
        result = ollama.ask_question(context, "I'm having trouble breathing, is that normal?")
    assert result.concern_flag is True
    assert result.concern_reason == payload["concern_reason"]


def test_ask_question_falls_back_to_mock_on_connection_error():
    context = {"procedure": "Laparoscopic appendectomy", "latest_risk_level": "low"}
    with patch.object(ollama.httpx, "post", side_effect=ollama.httpx.ConnectError("refused")):
        result = ollama.ask_question(context, "Is a fever normal?")
    assert result.answer.startswith("[ollama unavailable:")


def test_ask_question_grounds_in_discharge_instructions():
    """Direct context injection: discharge_instructions is part of
    patient_context and gets dumped straight into the prompt (no retrieval
    step) -- verify it's actually present in the outgoing request."""
    payload = {"answer": "Yes, keep icing as instructed.", "concern_flag": False, "concern_reason": ""}
    context = {
        "procedure": "Total knee replacement",
        "latest_risk_level": "low",
        "discharge_instructions": "Ice 20 minutes at a time, several times a day.",
    }
    with patch.object(ollama.httpx, "post", return_value=_fake_httpx_response(json.dumps(payload))) as post:
        ollama.ask_question(context, "Should I still be icing my knee?")
    sent_prompt = post.call_args.kwargs["json"]["messages"][0]["content"]
    assert "Ice 20 minutes at a time, several times a day." in sent_prompt

"""Unit tests for the mock provider's ask_question (app/models_ai/mock.py).

Covers the deterministic keyword-based concern_flag heuristic and the
discharge_instructions grounding path.
"""
from __future__ import annotations

from app.models_ai import mock


def _context(**overrides) -> dict:
    base = {"procedure": "Total knee replacement", "latest_risk_level": "low"}
    base.update(overrides)
    return base


# --- concern_flag heuristic -----------------------------------------------------

def test_concern_flag_false_for_routine_question():
    result = mock.ask_question(_context(), "Is some redness normal?")
    assert result.concern_flag is False
    assert result.concern_reason == ""


def test_concern_flag_true_for_worsening_symptoms():
    result = mock.ask_question(_context(), "My pain is getting worse, is that ok?")
    assert result.concern_flag is True
    assert result.concern_reason != ""


def test_concern_flag_true_for_emergency_keyword():
    result = mock.ask_question(_context(), "Should I go to the ER or call 911?")
    assert result.concern_flag is True


def test_concern_flag_false_for_words_containing_keyword_as_substring():
    # Regression: "er" must match as its own word, not as a substring of
    # ordinary words like "were"/"instructions".
    result = mock.ask_question(_context(), "What were my instructions about icing?")
    assert result.concern_flag is False


def test_concern_flag_true_for_bleeding_keyword():
    result = mock.ask_question(_context(), "It won't stop bleeding, what do I do?")
    assert result.concern_flag is True


def test_concern_flag_is_case_insensitive():
    result = mock.ask_question(_context(), "I am SCARED, this looks SEVERE")
    assert result.concern_flag is True


# --- discharge_instructions grounding -------------------------------------------

def test_answer_references_discharge_instructions_when_relevant():
    instructions = "Ice 20 minutes at a time, several times a day."
    result = mock.ask_question(
        _context(discharge_instructions=instructions),
        "What were my instructions about icing?",
    )
    assert instructions in result.answer


def test_generic_fallback_does_not_require_discharge_instructions():
    result = mock.ask_question(_context(discharge_instructions=""), "What's the weather like?")
    assert result.answer  # non-empty, doesn't crash without instructions present


# --- Determinism -----------------------------------------------------------------

def test_ask_question_is_deterministic():
    context = _context()
    first = mock.ask_question(context, "Is a fever normal?")
    second = mock.ask_question(context, "Is a fever normal?")
    assert first == second

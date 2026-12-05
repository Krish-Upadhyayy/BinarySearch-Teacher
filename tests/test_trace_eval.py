"""Tests for Concept Card ground truth, Gemini structured output, and fallback mode."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from app.ai_tutor import FALLBACK_NOTICE, evaluate_learner_turn
from app.concept_card import (
    EXPECTED_INDEX,
    INSPECTED_VALUES,
    MID_SEQUENCE,
    PRACTICE_ARRAY,
    PRACTICE_TARGET,
    REFERENCE_ITERATIONS,
    REFERENCE_SOLUTION_TEXT,
)
from app.models import RunStateOut, TutorAIResponse


def _dummy_run() -> RunStateOut:
    return RunStateOut(
        id="run-1",
        status="active",
        turn_count=0,
        hint_count=0,
        clarification_used=0,
        hints_given=[],
        misconceptions=[],
        is_fallback=False,
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )


def test_concept_card_ground_truth() -> None:
    assert PRACTICE_ARRAY == [3, 8, 12, 17, 23, 31, 38, 42, 56]
    assert PRACTICE_TARGET == 31
    assert EXPECTED_INDEX == 5
    assert PRACTICE_ARRAY[EXPECTED_INDEX] == PRACTICE_TARGET
    assert MID_SEQUENCE == [4, 6, 5]
    assert INSPECTED_VALUES == [23, 38, 31]
    assert len(REFERENCE_ITERATIONS) == 3
    assert "**Iteration 1:**" in REFERENCE_SOLUTION_TEXT
    assert "**Iteration 2:**" in REFERENCE_SOLUTION_TEXT
    assert "**Iteration 3:**" in REFERENCE_SOLUTION_TEXT
    assert "**Final Result:**" in REFERENCE_SOLUTION_TEXT
    assert "4, 6, 5" in REFERENCE_SOLUTION_TEXT
    assert "search successful: **Yes**" in REFERENCE_SOLUTION_TEXT


def test_fallback_when_api_key_missing(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    resp, is_fallback = evaluate_learner_turn(
        _dummy_run(),
        [],
        "low=0, high=8, mid=4 gives 23 < 31, so low=5, mid=6 gives 38 > 31, so high=5, mid=5 gives 31 at index 5",
        new_turn=1,
        can_clarify=True,
        max_hints_allowed=2,
    )
    assert is_fallback is True
    assert resp.classification == "correct"
    assert FALLBACK_NOTICE == "Fallback Mode (AI service unavailable)"


def test_fallback_when_gemini_raises_exception(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-test")
    with patch("app.ai_tutor.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.side_effect = RuntimeError("Network error")
        resp, is_fallback = evaluate_learner_turn(
            _dummy_run(),
            [],
            "I think we check index 0 first",
            new_turn=1,
            can_clarify=True,
            max_hints_allowed=2,
        )
    assert is_fallback is True
    assert resp.classification == "incorrect"


def test_mocked_gemini_structured_output(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-test")
    expected = TutorAIResponse(
        classification="partial",
        tutor_reply="Good start with mid=4! What is the new low boundary?",
        identified_misconceptions=["Missing low=5 update"],
        demonstrated_checkpoints=["first midpoint calculation"],
    )
    mock_response = MagicMock()
    mock_response.text = expected.model_dump_json()

    with patch("app.ai_tutor.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.return_value = mock_response
        resp, is_fallback = evaluate_learner_turn(
            _dummy_run(),
            [],
            "mid is 4 which is 23",
            new_turn=1,
            can_clarify=True,
            max_hints_allowed=2,
        )
    assert is_fallback is False
    assert resp.classification == "partial"
    assert "mid=4" in resp.tutor_reply

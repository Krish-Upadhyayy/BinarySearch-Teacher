"""Tests for server-side Socratic state machine rules."""

from __future__ import annotations

from pathlib import Path
import pytest

from app import db
from app.models import TutorAIResponse
from app.state_machine import RunCompletedError, process_learner_turn


def _make_db(tmp_path: Path) -> str:
    db_path = str(tmp_path / "test_sm.db")
    db.init_db(db_path)
    return db_path


def test_correct_turn_1_demonstrated_understanding(tmp_path: Path) -> None:
    db_path = _make_db(tmp_path)
    run = db.create_run(db_path)

    def mock_eval(run_state, history, msg, new_turn, can_clarify, max_hints):
        return (
            TutorAIResponse(
                classification="correct",
                tutor_reply="Great job tracing mid=4 (23), mid=6 (38), and mid=5 (31)!",
                demonstrated_checkpoints=["mid calculation", "boundary update"],
            ),
            False,
        )

    resp = process_learner_turn(db_path, run.id, "low=0, high=8, mid=4 -> 23 < 31 -> low=5, mid=6 -> 38 > 31 -> high=5, mid=5 -> 31 at index 5", evaluator=mock_eval)
    assert resp.run.status == "completed"
    assert resp.run.turn_count == 1
    assert resp.run.hint_count == 0
    assert resp.run.understanding_label == "Demonstrated Understanding"

    with pytest.raises(RunCompletedError):
        process_learner_turn(db_path, run.id, "Another message", evaluator=mock_eval)


def test_clarification_does_not_lower_label_and_caps_hints_to_one(tmp_path: Path) -> None:
    db_path = _make_db(tmp_path)
    run = db.create_run(db_path)

    # Turn 1: neutral clarification
    def eval_clarify(run_state, history, msg, new_turn, can_clarify, max_hints):
        assert can_clarify is True
        return (
            TutorAIResponse(
                classification="needs_clarification",
                tutor_reply="Could you clarify which boundaries you start with?",
            ),
            False,
        )

    r1 = process_learner_turn(db_path, run.id, "check middle", evaluator=eval_clarify)
    assert r1.run.status == "active"
    assert r1.run.turn_count == 1
    assert r1.run.clarification_used == 1
    assert r1.run.hint_count == 0

    # Turn 2: correct without hints -> still Demonstrated Understanding
    def eval_correct(run_state, history, msg, new_turn, can_clarify, max_hints):
        assert can_clarify is False
        assert max_hints == 1
        return (
            TutorAIResponse(
                classification="correct",
                tutor_reply="Spot on!",
            ),
            False,
        )

    r2 = process_learner_turn(db_path, run.id, "low=0, high=8, mid=4 (23), low=5, mid=6 (38), high=5, mid=5 (31)", evaluator=eval_correct)
    assert r2.run.status == "completed"
    assert r2.run.understanding_label == "Demonstrated Understanding"
    assert r2.run.clarification_used == 1
    assert r2.run.hint_count == 0


def test_clarification_turn_1_limits_total_hints_to_one(tmp_path: Path) -> None:
    db_path = _make_db(tmp_path)
    run = db.create_run(db_path)

    r1 = process_learner_turn(
        db_path,
        run.id,
        "start middle",
        evaluator=lambda *_: (TutorAIResponse(classification="needs_clarification", tutor_reply="How do you pick low and high?"), False),
    )
    assert r1.run.clarification_used == 1

    r2 = process_learner_turn(
        db_path,
        run.id,
        "maybe index 2",
        evaluator=lambda *_: (TutorAIResponse(classification="incorrect", tutor_reply="Hint 1: compute mid = floor((0+8)/2) = 4."), False),
    )
    assert r2.run.hint_count == 1
    assert r2.run.status == "active"

    # Turn 3 still incorrect -> completes with solution, hint_count remains 1
    r3 = process_learner_turn(
        db_path,
        run.id,
        "still unsure",
        evaluator=lambda *_: (TutorAIResponse(classification="incorrect", tutor_reply="Should not be used as hint 2"), False),
    )
    assert r3.run.turn_count == 3
    assert r3.run.hint_count == 1
    assert r3.run.status == "completed"
    assert r3.run.understanding_label == "Getting Started"
    assert "index `5`" in r3.messages[-1].content


def test_partial_then_correct_gives_developing(tmp_path: Path) -> None:
    db_path = _make_db(tmp_path)
    run = db.create_run(db_path)

    r1 = process_learner_turn(
        db_path,
        run.id,
        "mid is 4 which is 23",
        evaluator=lambda *_: (
            TutorAIResponse(
                classification="partial",
                tutor_reply="Good start with mid=4 (23). How do low and high update?",
                identified_misconceptions=["Did not update low/high after first comparison"],
            ),
            False,
        ),
    )
    assert r1.run.hint_count == 1
    assert r1.run.status == "active"

    r2 = process_learner_turn(
        db_path,
        run.id,
        "low=5, high=8, mid=6 (38 > 31), high=5, mid=5 (31)",
        evaluator=lambda *_: (
            TutorAIResponse(classification="correct", tutor_reply="Exactly right!"),
            False,
        ),
    )
    assert r2.run.status == "completed"
    assert r2.run.understanding_label == "Developing"
    assert r2.run.hint_count == 1


def test_explicit_show_solution_ends_run(tmp_path: Path) -> None:
    db_path = _make_db(tmp_path)
    run = db.create_run(db_path)

    resp = process_learner_turn(db_path, run.id, "Show me the answer", action="message")
    assert resp.run.status == "completed"
    assert resp.run.turn_count == 1
    assert resp.run.hint_count == 0
    assert resp.run.understanding_label == "Getting Started"
    assert "31" in resp.messages[-1].content
    assert "index `5`" in resp.messages[-1].content

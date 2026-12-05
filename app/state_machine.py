"""Server-side Socratic state machine enforcing all turn, hint, clarification, and completion rules."""

from __future__ import annotations

from typing import Callable, Optional

from app import db
from app.ai_tutor import (
    FALLBACK_NOTICE,
    HINT_1_FALLBACK,
    HINT_2_FALLBACK,
    evaluate_learner_turn,
)
from app.concept_card import REFERENCE_SOLUTION_TEXT
from app.guardrails import (
    build_redirect_message,
    is_clearly_off_topic,
    is_empty_or_whitespace,
    is_explicit_show_solution,
    is_prompt_injection,
    sanitize_clarification,
    sanitize_no_percentages,
)
from app.models import RunStateOut, TutorAIResponse, TurnResponse, UnderstandingLabel


class RunNotFoundError(Exception):
    """Raised when a run ID does not exist."""


class RunCompletedError(Exception):
    """Raised when a turn is submitted to an already completed or maxed-out run."""


EvaluatorFn = Callable[
    [RunStateOut, list, str, int, bool, int],
    tuple[TutorAIResponse, bool],
]


def _merge_misconceptions(existing: list[str], incoming: list[str]) -> list[str]:
    merged = list(existing)
    for item in incoming:
        cleaned = item.strip()
        if cleaned and cleaned not in merged:
            merged.append(cleaned)
    return merged


def _build_completion_metadata(
    label: UnderstandingLabel,
    ai_explanation: Optional[str],
    ai_next_step: Optional[str],
    misconceptions: list[str],
    hint_count: int,
    clarification_used: int,
    triggered_solution: bool,
) -> tuple[str, str]:
    """Generate evidence-based explanation (without percentages) and 1 Concept-Card next step."""
    if ai_explanation and label != "Getting Started":
        explanation = sanitize_no_percentages(ai_explanation.strip())
    elif label == "Demonstrated Understanding":
        clar_note = " after a neutral clarification" if clarification_used > 0 else ""
        explanation = (
            f"Assigned Demonstrated Understanding because you accurately traced Binary Search "
            f"to index 5 without needing any hints{clar_note}."
        )
    elif label == "Developing":
        explanation = (
            f"Assigned Developing because you reached the correct Binary Search trace and target index 5 "
            f"after receiving {hint_count} progressive hint(s)."
        )
    elif triggered_solution:
        explanation = (
            "Assigned Getting Started because you requested the worked solution before completing "
            "the Binary Search trace independently."
        )
    else:
        gap_note = f" Observed gap(s): {'; '.join(misconceptions[:2])}." if misconceptions else ""
        explanation = (
            "Assigned Getting Started because the 3-turn run ended before a complete, accurate "
            f"Binary Search trace to index 5 was demonstrated.{gap_note}"
        )

    if ai_next_step and label != "Getting Started":
        next_step = sanitize_no_percentages(ai_next_step.strip())
    elif label == "Demonstrated Understanding":
        next_step = (
            "Trace Binary Search on `[3, 8, 12, 17, 23, 31, 38, 42, 56]` for an absent target like `25` "
            "to verify how `low > high` ends the loop."
        )
    elif misconceptions:
        next_step = (
            f"Practice tracing `mid = floor((low + high) / 2)` and updating `low = mid + 1` or `high = mid - 1` "
            f"step-by-step on a small sorted array (focus: {misconceptions[0]})."
        )
    else:
        next_step = (
            "Walk through Iteration 1 (`low=0, high=8, mid=4, array[4]=23`) and Iteration 2 "
            "(`low=5, high=8, mid=6, array[6]=38`) to reinforce how each step halves the search range."
        )

    return explanation, next_step


def process_learner_turn(
    db_path: str,
    run_id: str,
    message: str,
    action: str = "message",
    evaluator: EvaluatorFn = evaluate_learner_turn,
) -> TurnResponse:
    """Process one learner turn, enforcing all state machine rules server-side."""
    run = db.get_run(db_path, run_id)
    if run is None:
        raise RunNotFoundError(f"Run '{run_id}' not found.")

    if run.status == "completed" or run.turn_count >= 3:
        raise RunCompletedError("This run is already completed. Start a new run to continue.")

    new_turn = run.turn_count + 1
    display_learner_msg = message.strip() if message.strip() else ("[Show Solution]" if action == "show_solution" else "[Empty message]")
    db.add_message(
        db_path,
        run_id,
        turn_number=new_turn,
        role="learner",
        message_type="attempt",
        content=display_learner_msg,
    )

    # 1. Explicit Show Solution (never triggered by prompt injection)
    if is_explicit_show_solution(message, action):
        explanation, next_step = _build_completion_metadata(
            label="Getting Started",
            ai_explanation=None,
            ai_next_step=None,
            misconceptions=run.misconceptions,
            hint_count=run.hint_count,
            clarification_used=run.clarification_used,
            triggered_solution=True,
        )
        db.add_message(
            db_path,
            run_id,
            turn_number=new_turn,
            role="tutor",
            message_type="solution",
            content=REFERENCE_SOLUTION_TEXT,
        )
        updated = db.update_run(
            db_path,
            run_id,
            status="completed",
            turn_count=new_turn,
            hint_count=run.hint_count,
            clarification_used=run.clarification_used,
            hints_given=run.hints_given,
            misconceptions=run.misconceptions,
            understanding_label="Getting Started",
            understanding_explanation=explanation,
            next_step=next_step,
            is_fallback=run.is_fallback,
        )
        return TurnResponse(run=updated, messages=db.get_messages(db_path, run_id))

    # 2. Deterministic pre-checks: empty/whitespace, prompt injection, clearly off-topic
    redirect_reason: Optional[str] = None
    if is_empty_or_whitespace(message):
        redirect_reason = "empty"
    elif is_prompt_injection(message):
        redirect_reason = "prompt_injection"
    elif is_clearly_off_topic(message):
        redirect_reason = "off_topic"

    if redirect_reason is not None:
        return _handle_redirect_or_turn3_end(
            db_path=db_path,
            run=run,
            new_turn=new_turn,
            redirect_reason=redirect_reason,
            is_fallback=False,
        )

    # 3. Call AI Tutor (with mandatory fallback)
    history = db.get_messages(db_path, run_id)
    # Remove the just-added learner message from history passed as prior context
    prior_history = history[:-1] if history else []
    can_clarify = (run.clarification_used == 0) and (new_turn < 3)
    # Crucial rule: if a clarifying question was used in Turn 1 (or any prior turn), at most 1 hint total.
    max_hints_allowed = 1 if run.clarification_used >= 1 else 2

    ai_resp, used_fallback = evaluator(
        run,
        prior_history,
        message,
        new_turn,
        can_clarify,
        max_hints_allowed,
    )
    run_is_fallback = run.is_fallback or used_fallback
    fallback_notice = FALLBACK_NOTICE if used_fallback else None

    classification = ai_resp.classification
    misconceptions = _merge_misconceptions(run.misconceptions, ai_resp.identified_misconceptions)

    # Enforce AI-detected off-topic / prompt injection without incrementing hint_count
    if classification in ("off_topic", "prompt_injection"):
        return _handle_redirect_or_turn3_end(
            db_path=db_path,
            run=run,
            new_turn=new_turn,
            redirect_reason=classification,
            is_fallback=run_is_fallback,
            fallback_notice=fallback_notice,
            custom_redirect=ai_resp.tutor_reply,
        )

    # Handle correct answer (on any turn 1..3)
    if classification == "correct":
        label: UnderstandingLabel = "Demonstrated Understanding" if run.hint_count == 0 else "Developing"
        explanation, next_step = _build_completion_metadata(
            label=label,
            ai_explanation=ai_resp.understanding_explanation,
            ai_next_step=ai_resp.next_step,
            misconceptions=misconceptions,
            hint_count=run.hint_count,
            clarification_used=run.clarification_used,
            triggered_solution=False,
        )
        db.add_message(
            db_path,
            run_id,
            turn_number=new_turn,
            role="tutor",
            message_type="evaluation",
            content=sanitize_no_percentages(ai_resp.tutor_reply),
            is_fallback=used_fallback,
        )
        updated = db.update_run(
            db_path,
            run_id,
            status="completed",
            turn_count=new_turn,
            hint_count=run.hint_count,
            clarification_used=run.clarification_used,
            hints_given=run.hints_given,
            misconceptions=misconceptions,
            understanding_label=label,
            understanding_explanation=explanation,
            next_step=next_step,
            is_fallback=run_is_fallback,
        )
        return TurnResponse(
            run=updated,
            messages=db.get_messages(db_path, run_id),
            fallback_notice=fallback_notice,
        )

    # Handle Turn 3 unsuccessful completion (partial, incorrect, or needs_clarification on final turn)
    if new_turn >= 3:
        explanation, next_step = _build_completion_metadata(
            label="Getting Started",
            ai_explanation=None,
            ai_next_step=ai_resp.next_step,
            misconceptions=misconceptions,
            hint_count=run.hint_count,
            clarification_used=run.clarification_used,
            triggered_solution=False,
        )
        content = (
            "That was your 3rd and final turn for this run. "
            f"{REFERENCE_SOLUTION_TEXT}"
        )
        db.add_message(
            db_path,
            run_id,
            turn_number=new_turn,
            role="tutor",
            message_type="solution",
            content=content,
            is_fallback=used_fallback,
        )
        updated = db.update_run(
            db_path,
            run_id,
            status="completed",
            turn_count=new_turn,
            hint_count=run.hint_count,
            clarification_used=run.clarification_used,
            hints_given=run.hints_given,
            misconceptions=misconceptions,
            understanding_label="Getting Started",
            understanding_explanation=explanation,
            next_step=next_step,
            is_fallback=run_is_fallback,
        )
        return TurnResponse(
            run=updated,
            messages=db.get_messages(db_path, run_id),
            fallback_notice=fallback_notice,
        )

    # Handle neutral clarifying question (Turn 1 or Turn 2 only if clarification_used == 0)
    if classification == "needs_clarification" and can_clarify:
        clarify_text = sanitize_clarification(ai_resp.tutor_reply)
        db.add_message(
            db_path,
            run_id,
            turn_number=new_turn,
            role="tutor",
            message_type="clarification",
            content=clarify_text,
            is_fallback=used_fallback,
        )
        updated = db.update_run(
            db_path,
            run_id,
            status="active",
            turn_count=new_turn,
            hint_count=run.hint_count,
            clarification_used=run.clarification_used + 1,
            hints_given=run.hints_given,
            misconceptions=misconceptions,
            understanding_label=None,
            understanding_explanation=None,
            next_step=None,
            is_fallback=run_is_fallback,
        )
        return TurnResponse(
            run=updated,
            messages=db.get_messages(db_path, run_id),
            fallback_notice=fallback_notice,
        )

    # Handle partial / incorrect on Turn 1 or Turn 2 -> progressive hint (respecting max_hints_allowed)
    new_hint_count = run.hint_count
    new_hints_given = list(run.hints_given)
    reply_text = ai_resp.tutor_reply.strip()

    if run.hint_count < max_hints_allowed:
        new_hint_count += 1
        if not reply_text or reply_text in new_hints_given:
            reply_text = HINT_1_FALLBACK if new_hint_count == 1 else HINT_2_FALLBACK
        new_hints_given.append(reply_text)
        msg_type = "hint"
    else:
        # Hint budget exhausted (e.g., clarification used in Turn 1 and Hint 1 used in Turn 2)
        reply_text = (
            "Use the hint you already received to trace the remaining step(s) for finding `31` "
            "in `[3, 8, 12, 17, 23, 31, 38, 42, 56]`—what are the next `low`, `high`, `mid`, and final index?"
        )
        msg_type = "redirect"

    db.add_message(
        db_path,
        run_id,
        turn_number=new_turn,
        role="tutor",
        message_type=msg_type,
        content=reply_text,
        is_fallback=used_fallback,
    )
    updated = db.update_run(
        db_path,
        run_id,
        status="active",
        turn_count=new_turn,
        hint_count=new_hint_count,
        clarification_used=run.clarification_used,
        hints_given=new_hints_given,
        misconceptions=misconceptions,
        understanding_label=None,
        understanding_explanation=None,
        next_step=None,
        is_fallback=run_is_fallback,
    )
    return TurnResponse(
        run=updated,
        messages=db.get_messages(db_path, run_id),
        fallback_notice=fallback_notice,
    )


def _handle_redirect_or_turn3_end(
    *,
    db_path: str,
    run: RunStateOut,
    new_turn: int,
    redirect_reason: str,
    is_fallback: bool,
    fallback_notice: Optional[str] = None,
    custom_redirect: Optional[str] = None,
) -> TurnResponse:
    if new_turn >= 3:
        explanation, next_step = _build_completion_metadata(
            label="Getting Started",
            ai_explanation=None,
            ai_next_step=None,
            misconceptions=run.misconceptions,
            hint_count=run.hint_count,
            clarification_used=run.clarification_used,
            triggered_solution=False,
        )
        content = (
            "That was your 3rd and final turn for this run. "
            f"{REFERENCE_SOLUTION_TEXT}"
        )
        db.add_message(
            db_path,
            run.id,
            turn_number=new_turn,
            role="tutor",
            message_type="solution",
            content=content,
            is_fallback=is_fallback,
        )
        updated = db.update_run(
            db_path,
            run.id,
            status="completed",
            turn_count=new_turn,
            hint_count=run.hint_count,
            clarification_used=run.clarification_used,
            hints_given=run.hints_given,
            misconceptions=run.misconceptions,
            understanding_label="Getting Started",
            understanding_explanation=explanation,
            next_step=next_step,
            is_fallback=is_fallback,
        )
        return TurnResponse(
            run=updated,
            messages=db.get_messages(db_path, run.id),
            fallback_notice=fallback_notice,
        )

    redirect_text = custom_redirect.strip() if (custom_redirect and redirect_reason == "off_topic") else build_redirect_message(redirect_reason)
    db.add_message(
        db_path,
        run.id,
        turn_number=new_turn,
        role="tutor",
        message_type="redirect",
        content=redirect_text,
        is_fallback=is_fallback,
    )
    updated = db.update_run(
        db_path,
        run.id,
        status="active",
        turn_count=new_turn,
        hint_count=run.hint_count,
        clarification_used=run.clarification_used,
        hints_given=run.hints_given,
        misconceptions=run.misconceptions,
        understanding_label=None,
        understanding_explanation=None,
        next_step=None,
        is_fallback=is_fallback,
    )
    return TurnResponse(
        run=updated,
        messages=db.get_messages(db_path, run.id),
        fallback_notice=fallback_notice,
    )

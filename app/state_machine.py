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
from app.models import MessageType, RunStateOut, TutorAIResponse, TurnResponse, UnderstandingLabel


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


def _complete_run(
    *,
    db_path: str,
    run: RunStateOut,
    new_turn: int,
    learner_content: str,
    message_type: MessageType,
    reply_content: str,
    label: UnderstandingLabel,
    misconceptions: list[str],
    ai_explanation: Optional[str] = None,
    ai_next_step: Optional[str] = None,
    triggered_solution: bool = False,
    used_fallback: bool = False,
    fallback_notice: Optional[str] = None,
) -> TurnResponse:
    """Persist learner message, final tutor message, and completed run state atomically."""
    explanation, next_step = _build_completion_metadata(
        label=label,
        ai_explanation=ai_explanation,
        ai_next_step=ai_next_step,
        misconceptions=misconceptions,
        hint_count=run.hint_count,
        clarification_used=run.clarification_used,
        triggered_solution=triggered_solution,
    )
    updated, messages = db.save_turn_atomically(
        db_path,
        run.id,
        turn_number=new_turn,
        learner_content=learner_content,
        tutor_message_type=message_type,
        tutor_content=reply_content,
        tutor_is_fallback=used_fallback,
        status="completed",
        hint_count=run.hint_count,
        clarification_used=run.clarification_used,
        hints_given=run.hints_given,
        misconceptions=misconceptions,
        understanding_label=label,
        understanding_explanation=explanation,
        next_step=next_step,
        run_is_fallback=run.is_fallback or used_fallback,
    )
    return TurnResponse(
        run=updated,
        messages=messages,
        fallback_notice=fallback_notice,
    )


def _continue_run(
    *,
    db_path: str,
    run: RunStateOut,
    new_turn: int,
    learner_content: str,
    message_type: MessageType,
    reply_content: str,
    hint_count: int,
    clarification_used: int,
    hints_given: list[str],
    misconceptions: list[str],
    used_fallback: bool = False,
    fallback_notice: Optional[str] = None,
) -> TurnResponse:
    """Persist learner message, intermediate tutor reply, and active run state atomically."""
    updated, messages = db.save_turn_atomically(
        db_path,
        run.id,
        turn_number=new_turn,
        learner_content=learner_content,
        tutor_message_type=message_type,
        tutor_content=reply_content,
        tutor_is_fallback=used_fallback,
        status="active",
        hint_count=hint_count,
        clarification_used=clarification_used,
        hints_given=hints_given,
        misconceptions=misconceptions,
        understanding_label=None,
        understanding_explanation=None,
        next_step=None,
        run_is_fallback=run.is_fallback or used_fallback,
    )
    return TurnResponse(
        run=updated,
        messages=messages,
        fallback_notice=fallback_notice,
    )


def _handle_redirect_or_turn3_end(
    *,
    db_path: str,
    run: RunStateOut,
    new_turn: int,
    learner_content: str,
    redirect_reason: str,
    used_fallback: bool = False,
    fallback_notice: Optional[str] = None,
    custom_redirect: Optional[str] = None,
) -> TurnResponse:
    if new_turn >= 3:
        return _complete_run(
            db_path=db_path,
            run=run,
            new_turn=new_turn,
            learner_content=learner_content,
            message_type="solution",
            reply_content=f"That was your 3rd and final turn for this run. {REFERENCE_SOLUTION_TEXT}",
            label="Getting Started",
            misconceptions=run.misconceptions,
            used_fallback=used_fallback,
            fallback_notice=fallback_notice,
        )

    redirect_text = (
        custom_redirect.strip()
        if (custom_redirect and redirect_reason == "off_topic")
        else build_redirect_message(redirect_reason)
    )
    return _continue_run(
        db_path=db_path,
        run=run,
        new_turn=new_turn,
        learner_content=learner_content,
        message_type="redirect",
        reply_content=redirect_text,
        hint_count=run.hint_count,
        clarification_used=run.clarification_used,
        hints_given=run.hints_given,
        misconceptions=run.misconceptions,
        used_fallback=used_fallback,
        fallback_notice=fallback_notice,
    )


def process_learner_turn(
    db_path: str,
    run_id: str,
    message: str,
    action: str = "message",
    evaluator: EvaluatorFn = evaluate_learner_turn,
) -> TurnResponse:
    """Process one learner turn, enforcing all state machine rules server-side."""
    run, prior_history = db.get_run_with_messages(db_path, run_id)
    if run is None:
        raise RunNotFoundError(f"Run '{run_id}' not found.")

    if run.status == "completed" or run.turn_count >= 3:
        raise RunCompletedError("This run is already completed. Start a new run to continue.")

    new_turn = run.turn_count + 1
    display_learner_msg = (
        message.strip()
        if message.strip()
        else ("[Show Solution]" if action == "show_solution" else "[Empty message]")
    )

    if is_explicit_show_solution(message, action):
        return _complete_run(
            db_path=db_path,
            run=run,
            new_turn=new_turn,
            learner_content=display_learner_msg,
            message_type="solution",
            reply_content=REFERENCE_SOLUTION_TEXT,
            label="Getting Started",
            misconceptions=run.misconceptions,
            triggered_solution=True,
        )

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
            learner_content=display_learner_msg,
            redirect_reason=redirect_reason,
        )

    can_clarify = (run.clarification_used == 0) and (new_turn < 3)
    max_hints_allowed = 1 if run.clarification_used >= 1 else 2

    ai_resp, used_fallback = evaluator(
        run,
        prior_history,
        message,
        new_turn,
        can_clarify,
        max_hints_allowed,
    )
    fallback_notice = FALLBACK_NOTICE if used_fallback else None
    classification = ai_resp.classification
    misconceptions = _merge_misconceptions(run.misconceptions, ai_resp.identified_misconceptions)

    if classification in ("off_topic", "prompt_injection"):
        return _handle_redirect_or_turn3_end(
            db_path=db_path,
            run=run,
            new_turn=new_turn,
            learner_content=display_learner_msg,
            redirect_reason=classification,
            used_fallback=used_fallback,
            fallback_notice=fallback_notice,
            custom_redirect=ai_resp.tutor_reply,
        )

    if classification == "correct":
        label: UnderstandingLabel = "Demonstrated Understanding" if run.hint_count == 0 else "Developing"
        return _complete_run(
            db_path=db_path,
            run=run,
            new_turn=new_turn,
            learner_content=display_learner_msg,
            message_type="evaluation",
            reply_content=sanitize_no_percentages(ai_resp.tutor_reply),
            label=label,
            misconceptions=misconceptions,
            ai_explanation=ai_resp.understanding_explanation,
            ai_next_step=ai_resp.next_step,
            used_fallback=used_fallback,
            fallback_notice=fallback_notice,
        )

    if new_turn >= 3:
        return _complete_run(
            db_path=db_path,
            run=run,
            new_turn=new_turn,
            learner_content=display_learner_msg,
            message_type="solution",
            reply_content=f"That was your 3rd and final turn for this run. {REFERENCE_SOLUTION_TEXT}",
            label="Getting Started",
            misconceptions=misconceptions,
            ai_next_step=ai_resp.next_step,
            used_fallback=used_fallback,
            fallback_notice=fallback_notice,
        )

    if classification == "needs_clarification" and can_clarify:
        return _continue_run(
            db_path=db_path,
            run=run,
            new_turn=new_turn,
            learner_content=display_learner_msg,
            message_type="clarification",
            reply_content=sanitize_clarification(ai_resp.tutor_reply),
            hint_count=run.hint_count,
            clarification_used=run.clarification_used + 1,
            hints_given=run.hints_given,
            misconceptions=misconceptions,
            used_fallback=used_fallback,
            fallback_notice=fallback_notice,
        )

    new_hint_count = run.hint_count
    new_hints_given = list(run.hints_given)
    reply_text = ai_resp.tutor_reply.strip()

    if run.hint_count < max_hints_allowed:
        new_hint_count += 1
        if not reply_text or reply_text in new_hints_given:
            reply_text = HINT_1_FALLBACK if new_hint_count == 1 else HINT_2_FALLBACK
        new_hints_given.append(reply_text)
        msg_type: MessageType = "hint"
    else:
        reply_text = (
            "Use the hint you already received to trace the remaining step(s) for finding `31` "
            "in `[3, 8, 12, 17, 23, 31, 38, 42, 56]`—what are the next `low`, `high`, `mid`, and final index?"
        )
        msg_type = "redirect"

    return _continue_run(
        db_path=db_path,
        run=run,
        new_turn=new_turn,
        learner_content=display_learner_msg,
        message_type=msg_type,
        reply_content=reply_text,
        hint_count=new_hint_count,
        clarification_used=run.clarification_used,
        hints_given=new_hints_given,
        misconceptions=misconceptions,
        used_fallback=used_fallback,
        fallback_notice=fallback_notice,
    )

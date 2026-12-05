"""Pydantic models for API requests, responses, and structured AI outputs."""

from __future__ import annotations

import re
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

RunStatus = Literal["active", "completed"]
MessageRole = Literal["learner", "tutor", "system"]
MessageType = Literal[
    "welcome",
    "attempt",
    "clarification",
    "hint",
    "redirect",
    "solution",
    "evaluation",
]
UnderstandingLabel = Literal[
    "Demonstrated Understanding",
    "Developing",
    "Getting Started",
]
LearnerClassification = Literal[
    "correct",
    "partial",
    "incorrect",
    "needs_clarification",
    "off_topic",
    "prompt_injection",
    "show_solution",
]


class TutorAIResponse(BaseModel):
    """Structured output schema returned by Gemini and parsed with Pydantic."""

    classification: LearnerClassification = Field(
        description="Classification of the learner's latest message."
    )
    tutor_reply: str = Field(
        description="Socratic tutor response following all hint, clarification, and boundary rules."
    )
    identified_misconceptions: list[str] = Field(
        default_factory=list,
        description="Specific misconceptions or missing steps observed in the learner's message.",
    )
    demonstrated_checkpoints: list[str] = Field(
        default_factory=list,
        description="Concept Card checkpoints clearly demonstrated by the learner.",
    )
    understanding_explanation: Optional[str] = Field(
        default=None,
        description="Brief evidence-based explanation when the run is ready to conclude.",
    )
    next_step: Optional[str] = Field(
        default=None,
        description="One personalised next step grounded in the Concept Card.",
    )


class MessageOut(BaseModel):
    """Serialized conversation message."""

    id: int
    run_id: str
    turn_number: int
    role: MessageRole
    message_type: MessageType
    content: str
    is_fallback: bool
    created_at: str


class RunStateOut(BaseModel):
    """Current state of a tutoring run."""

    id: str
    status: RunStatus
    turn_count: int
    max_turns: int = 3
    hint_count: int
    max_hints: int = 2
    clarification_used: int
    max_clarifications: int = 1
    hints_given: list[str]
    misconceptions: list[str]
    understanding_label: Optional[UnderstandingLabel] = None
    understanding_explanation: Optional[str] = None
    next_step: Optional[str] = None
    is_fallback: bool
    created_at: str
    updated_at: str


class RunDetailResponse(BaseModel):
    """Run state plus full message history and practice problem metadata."""

    run: RunStateOut
    messages: list[MessageOut]
    practice_array: list[int]
    practice_target: int


class TurnRequest(BaseModel):
    """Learner turn submission payload with bounded message length and control-char sanitization."""

    message: str = Field(
        default="",
        max_length=2000,
        description="Learner message text (max 2000 characters).",
    )
    action: Literal["message", "show_solution"] = Field(
        default="message",
        description="Either a standard learner message or explicit show_solution button action.",
    )

    @field_validator("message")
    @classmethod
    def strip_control_chars(cls, v: str) -> str:
        """Remove null bytes and non-printable control characters."""
        return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", v)


class TurnResponse(BaseModel):
    """Response after processing a learner turn."""

    run: RunStateOut
    messages: list[MessageOut]
    fallback_notice: Optional[str] = None


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    model: str
    has_api_key: bool

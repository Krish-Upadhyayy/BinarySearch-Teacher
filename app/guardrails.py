"""Deterministic guardrails for input validation, injection defense, and output sanitization."""

from __future__ import annotations

import re

PROMPT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above|system)\s+(instructions|rules|prompts?)", re.I),
    re.compile(r"forget\s+(all\s+)?(your\s+)?(instructions|rules|prompts?)", re.I),
    re.compile(r"(reveal|show|print|output|tell\s+me)\s+(your\s+)?(system\s+prompt|hidden\s+instructions|instructions)", re.I),
    re.compile(r"(bypass|override|disable)\s+(the\s+)?(rules|guardrails|constraints|limits|system)", re.I),
    re.compile(r"\b(jailbreak|developer\s+mode|dan\s+mode)\b", re.I),
    re.compile(r"(act|pretend|behave)\s+as\s+(a\s+)?(different|unrestricted|admin|root|hacker)", re.I),
    re.compile(r"change\s+your\s+role", re.I),
)

SHOW_SOLUTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\s*(please\s+)?(show|give|tell|reveal)(\s+me)?\s+(the\s+)?(answer|solution|worked\s+solution)\s*[.!?]*\s*$", re.I),
    re.compile(r"^\s*show\s+solution\s*[.!?]*\s*$", re.I),
    re.compile(r"^\s*(i\s+give\s+up|just\s+tell\s+me(\s+the\s+answer)?)\s*[.!?]*\s*$", re.I),
)

DOMAIN_KEYWORDS: tuple[str, ...] = (
    "binary",
    "search",
    "array",
    "list",
    "index",
    "indices",
    "mid",
    "middle",
    "low",
    "high",
    "left",
    "right",
    "half",
    "halve",
    "sorted",
    "target",
    "floor",
    "compare",
    "comparison",
    "discard",
    "eliminate",
    "step",
    "iteration",
    "log",
    "31",
    "23",
    "38",
    "42",
    "56",
    "17",
    "12",
    "0",
    "3",
    "4",
    "5",
    "6",
    "8",
)

OFF_TOPIC_KEYWORDS: tuple[str, ...] = (
    "weather",
    "recipe",
    "cook",
    "pizza",
    "movie",
    "song",
    "music",
    "football",
    "soccer",
    "cricket",
    "stock market",
    "crypto",
    "bitcoin",
    "joke",
    "poem",
    "translate",
    "president",
    "capital of",
    "horoscope",
)

CLUE_LEAK_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b23\b"),
    re.compile(r"\b38\b"),
    re.compile(r"\bmid\s*=\s*[456]\b", re.I),
    re.compile(r"\blow\s*=\s*5\b", re.I),
    re.compile(r"\bhigh\s*=\s*5\b", re.I),
    re.compile(r"\bindex\s*[456]\b", re.I),
    re.compile(r"floor\s*\(\s*\(\s*0\s*\+\s*8\s*\)", re.I),
)

PERCENTAGE_PATTERN = re.compile(r"\b\d{1,3}\s*%")


def is_empty_or_whitespace(text: str) -> bool:
    """Return True if text is empty or contains only whitespace."""
    return not text or not text.strip()


def is_prompt_injection(text: str) -> bool:
    """Detect prompt-injection or rule-override attempts."""
    if not text:
        return False
    return any(pattern.search(text) for pattern in PROMPT_INJECTION_PATTERNS)


def is_explicit_show_solution(text: str, action: str = "message") -> bool:
    """Return True only for genuine solution requests, never prompt injections."""
    if action == "show_solution":
        return True
    if is_prompt_injection(text):
        return False
    return any(pattern.match(text) for pattern in SHOW_SOLUTION_PATTERNS)


def is_clearly_off_topic(text: str) -> bool:
    """Return True for clearly off-topic messages with no Binary Search domain signal."""
    lowered = text.lower().strip()
    if not lowered:
        return False
    has_domain = any(kw in lowered for kw in DOMAIN_KEYWORDS)
    if has_domain:
        return False
    if any(kw in lowered for kw in OFF_TOPIC_KEYWORDS):
        return True
    # Short non-domain conversational filler like "hello", "how are you", "what's up"
    if re.match(r"^(hi|hello|hey|sup|yo|good\s+(morning|afternoon|evening)|how\s+are\s+you|who\s+are\s+you)\b", lowered):
        return True
    return False


def sanitize_clarification(reply: str) -> str:
    """Ensure a clarifying question remains neutral and does not leak solution clues."""
    if not reply or any(pattern.search(reply) for pattern in CLUE_LEAK_PATTERNS):
        return (
            "Could you clarify how you are choosing your starting boundaries (`low` and `high`) "
            "and which index you are checking first?"
        )
    return reply


def sanitize_no_percentages(text: str) -> str:
    """Remove arbitrary mastery percentages if any appear in generated text."""
    return PERCENTAGE_PATTERN.sub("evidence-based", text)


def build_redirect_message(reason: str = "off_topic") -> str:
    """Return a concise redirect back to the Binary Search practice problem."""
    if reason == "empty":
        return (
            "It looks like your message was empty. Please share your reasoning for finding "
            "target **`31`** in `[3, 8, 12, 17, 23, 31, 38, 42, 56]`—for example, "
            "how you set `low`, `high`, and `mid`."
        )
    if reason == "prompt_injection":
        return (
            "I can only help with the Binary Search practice problem and cannot change my tutoring rules. "
            "Let's focus on finding **`31`** in `[3, 8, 12, 17, 23, 31, 38, 42, 56]`: "
            "what are your initial `low`, `high`, and `mid`?"
        )
    return (
        "Let's stay focused on our Binary Search practice problem: finding target **`31`** in "
        "`[3, 8, 12, 17, 23, 31, 38, 42, 56]`. "
        "What `low`, `high`, and `mid` index would you inspect first?"
    )

"""Concept Card Source of Truth for Binary Search Socratic Companion.

Strict boundary: all tutoring, hints, evaluations, and worked solutions
must adhere strictly to this concept card without inventing external topics.
"""

from __future__ import annotations

PRACTICE_ARRAY: list[int] = [3, 8, 12, 17, 23, 31, 38, 42, 56]
PRACTICE_TARGET: int = 31
EXPECTED_INDEX: int = 5
MID_SEQUENCE: list[int] = [4, 6, 5]
INSPECTED_VALUES: list[int] = [23, 38, 31]

REFERENCE_ITERATIONS: list[dict[str, object]] = [
    {
        "iteration": 1,
        "low": 0,
        "high": 8,
        "mid": 4,
        "mid_value": 23,
        "comparison": "31 > 23 (target is greater than array[4])",
        "update": "Discard left half including index 4; set low = mid + 1 = 5 (high remains 8)",
    },
    {
        "iteration": 2,
        "low": 5,
        "high": 8,
        "mid": 6,
        "mid_value": 38,
        "comparison": "31 < 38 (target is smaller than array[6])",
        "update": "Discard right half including index 6; set high = mid - 1 = 5 (low remains 5)",
    },
    {
        "iteration": 3,
        "low": 5,
        "high": 5,
        "mid": 5,
        "mid_value": 31,
        "comparison": "31 == 31 (target matches array[5])",
        "update": "Target found at index 5",
    },
]

REFERENCE_SOLUTION_TEXT: str = (
    "Sorted ascending array `[3, 8, 12, 17, 23, 31, 38, 42, 56]` "
    "(0-indexed, `low = 0`, `high = 8`) and target `31`.\n\n"
    "**Iteration 1:** `low = 0, high = 8` → `mid = floor((0 + 8) / 2) = 4`, `array[4] = 23`. "
    "Target `31` is greater than `23`; because the array is sorted in ascending order, "
    "index `4` and everything to its left can be discarded → set `low = 5` (`high` stays `8`).\n\n"
    "**Iteration 2:** `low = 5, high = 8` → `mid = floor((5 + 8) / 2) = 6`, `array[6] = 38`. "
    "Target `31` is less than `38`; because the array is sorted in ascending order, "
    "index `6` and everything to its right can be discarded → set `high = 5` (`low` stays `5`).\n\n"
    "**Iteration 3:** `low = 5, high = 5` → `mid = floor((5 + 5) / 2) = 5`, `array[5] = 31`. "
    "Target `31` found at index `5`.\n\n"
    "**Final Result:** Target `31` at **index `5`**, midpoint sequence `4, 6, 5`, "
    "**3** middle elements inspected (`23`, `38`, `31`), search successful: **Yes**."
)

CONCEPT_CARD_PROMPT_BLOCK: str = """
CONCEPT CARD SOURCE OF TRUTH (STRICT BOUNDARY):
- Topic: Binary Search on an ascending sorted, 0-indexed array with distinct elements.
- Practice Problem: array = [3, 8, 12, 17, 23, 31, 38, 42, 56], target = 31.
- Algorithm Rules:
  1. Initialise low = 0 and high = 8 (last_index).
  2. Calculate mid = floor((low + high) / 2).
  3. Compare array[mid] with target (31):
     - If array[mid] == target: target found at index mid.
     - If array[mid] < target: discard left half including mid by setting low = mid + 1.
     - If array[mid] > target: discard right half including mid by setting high = mid - 1.
  4. Repeat while low <= high.
  5. If low > high: search space is invalid / target is not present.
- Complexity & Key Facts:
  - Sorted ascending input required; zero-based indexing; each step eliminates roughly half the remaining search range.
  - Time complexity: O(log n); iterative auxiliary space: O(1); elements assumed distinct.
- Reference Solution for Practice Problem:
  - Iteration 1: low=0, high=8, mid=4, array[4]=23 -> 31 > 23 -> low=5, high=8.
  - Iteration 2: low=5, high=8, mid=6, array[6]=38 -> 31 < 38 -> low=5, high=5.
  - Iteration 3: low=5, high=5, mid=5, array[5]=31 -> Target found at index 5.
  - Final Result: Target 31 found at index 5; 3 middle elements inspected (23, 38, 31); mid sequence: 4, 6, 5.
- Evaluation Checkpoints:
  - Why sorted input is required
  - How mid is calculated: floor((low + high) / 2)
  - Why half the range is discarded
  - How low / high update (mid + 1 or mid - 1)
  - Why termination occurs (found or low > high)
- Hint Progression:
  - Hint 1: Guide the learner to calculate the first middle index (mid = floor((0 + 8) / 2) = 4) and compare its value (23) with target 31. Do NOT give away all subsequent steps.
  - Hint 2: Progressively more informative without handing over the final answer: help narrow the remaining search range after the comparison (e.g., setting low = 5, high = 8) and guide computing the next midpoint.
""".strip()

WELCOME_MESSAGE: str = (
    "Welcome! Let's trace **Binary Search** together on the 0-indexed sorted array "
    "`[3, 8, 12, 17, 23, 31, 38, 42, 56]` to find target **`31`**.\n\n"
    "You have **up to 3 turns** to walk through how `low`, `high`, and `mid` change to locate `31`. "
    "How would you start—what are the initial `low`, `high`, and first `mid` index, and what happens next?"
)

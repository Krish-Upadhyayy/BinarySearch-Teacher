# BinarySearch Socratic Companion ("Teach, Don't Tell")

A Socratic AI tutor built with **FastAPI**, **SQLite**, **Vanilla JS**, and the **Google GenAI SDK** (`google-genai`) that guides learners to discover how **Binary Search** locates target **`31`** in the 0-indexed sorted array `[3, 8, 12, 17, 23, 31, 38, 42, 56]`.

## Key Features
- **Server-Side Socratic State Machine:**
  - Enforces a maximum of **3 learner turns** per run (including empty, off-topic, and prompt-injection messages).
  - Enforces up to **2 progressive hints** per run (or at most **1 hint** if a neutral clarifying question is used in Turn 1).
  - Enforces at most **1 neutral clarifying question** per run without revealing clues.
  - Supports explicit **Show Solution** (`Getting Started`) and automatic worked-solution reveal if Turn 3 ends unsuccessfully.
  - Assigns evidence-based Understanding Labels (`Demonstrated Understanding`, `Developing`, `Getting Started`) with 1 personalised Concept-Card next step.
- **Gemini Structured Output + Mandatory Fallback:**
  - Uses `google-genai` with Pydantic `TutorAIResponse` structured output (`GEMINI_API_KEY` and `GEMINI_MODEL` read server-side only).
  - Gracefully falls back to deterministic Concept-Card evaluation (`Fallback Mode (AI service unavailable)`) if the Gemini API is unavailable.
- **Zero Paid Services & Privacy-Safe:**
  - Runs on free/open-source libraries and local SQLite; collects no personal or student data.

## Local Setup & Run

```bash
cd binary-search-socratic-companion
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Optionally set GEMINI_API_KEY in .env (works in Fallback Mode without a key)
uvicorn app.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000` in your browser.

## Run Tests

```bash
cd binary-search-socratic-companion
.venv/bin/pytest -v
```

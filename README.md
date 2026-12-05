# BinarySearch Socratic Companion

An interactive **"Teach, Don't Tell"** Socratic AI tutor built with **FastAPI**, **SQLite**, **Vanilla JS**, and the **Google GenAI SDK** (`google-genai`). It guides learners to discover how **Binary Search** locates target **`31`** in the 0-indexed ascending sorted array `[3, 8, 12, 17, 23, 31, 38, 42, 56]`.

---

## Features

- **Server-Side Socratic State Machine:**
  - Enforces a maximum of **3 learner turns** per run (rejecting additional turns cleanly with HTTP `409`).
  - Enforces up to **2 progressive hints** per run—automatically capped at **1 hint** if a neutral clarifying question is used on Turn 1.
  - Permits at most **1 neutral clarifying question** per run without revealing solution clues.
  - Supports explicit **Show Solution** (`Getting Started`) and automatic worked-solution reveal if Turn 3 ends without a complete trace.
  - Assigns evidence-based Understanding Labels (`Demonstrated Understanding`, `Developing`, `Getting Started`) with an explanation (no arbitrary percentages) and **1 personalised next step**.
- **Concept-Card Grounded AI + Mandatory Fallback:**
  - Uses `google-genai` (`gemini-3.1-flash-lite` by default) with Pydantic `TutorAIResponse` structured output (`GEMINI_API_KEY` and `GEMINI_MODEL` read server-side only).
  - Automatically tries backup Gemini Flash-Lite models on transient `503` errors and falls back gracefully to a deterministic Concept-Card evaluator (`Fallback Mode (AI service unavailable)`) if the AI service is unreachable or unconfigured.
- **Deterministic Guardrails:**
  - Consumes a turn without incrementing `hint_count` on empty/whitespace, off-topic, and prompt-injection messages, redirecting the learner back to the practice problem.
  - Sanitizes clarifying questions to prevent accidental clue leaks.
- **Visual Split-Screen UI:**
  - **Left (Pinned):** Practice Problem (`[3, 8, 12, 17, 23, 31, 38, 42, 56]`, target `31`), 5 expected trace checkpoints, Algorithm Rules Reference, and an inline SVG **Binary Search Flow Diagram**.
  - **Right:** Run status counters, **Light / Dark Mode** toggle, WhatsApp-style chatbox, and a step-by-step **Worked Solution Sheet** with solid color-coded `low` / `high` / `mid` array range strips.
- **Zero Paid Dependencies & Privacy-Safe:**
  - Built exclusively with free/open-source libraries and local SQLite (`runs` and `messages` tables); collects no personal or student data.

---

## Project Structure

```text
binary-search-socratic-companion/
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── config.py
│   ├── concept_card.py
│   ├── models.py
│   ├── db.py
│   ├── guardrails.py
│   ├── ai_tutor.py
│   ├── state_machine.py
│   └── static/
│       ├── index.html
│       ├── styles.css
│       └── app.js
├── tests/
│   ├── __init__.py
│   ├── test_state_machine.py
│   ├── test_guardrails.py
│   ├── test_trace_eval.py
│   └── test_api_flow.py
├── .env.example
├── .gitignore
├── requirements.txt
├── render.yaml
└── README.md
```

---

## Local Setup & Run

```bash
git clone https://github.com/<YOUR_USERNAME>/binary-search-socratic-companion.git
cd binary-search-socratic-companion

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Add your GEMINI_API_KEY in .env (optional: runs in Fallback Mode without a key)

uvicorn app.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000` in your browser.

---

## API Endpoints

- `GET /` — Serves the interactive web UI.
- `GET /api/health` — Returns service status, configured model, and whether an API key is present.
- `POST /api/runs` — Starts a fresh tutoring run with reset counters and welcome message.
- `GET /api/runs/{run_id}` — Retrieves run state and chronological message history.
- `POST /api/runs/{run_id}/turn` — Submits a learner turn or `show_solution` action.

---

## Running Tests

```bash
.venv/bin/pytest -v
```

Covers state machine turn/hint/clarification caps, guardrails (empty, off-topic, prompt injection, clue sanitization), Concept Card ground truth & Gemini fallback/structured output, and end-to-end FastAPI flows (**14 tests passing**).

---

## Deployment (Render)

1. Push this repository to GitHub (`.env` is gitignored).
2. In Render, create a new **Blueprint** or **Web Service** from the repository (configured via `render.yaml`).
3. Add `GEMINI_API_KEY` in Render's **Environment Variables** and deploy.

"""FastAPI application entrypoint for BinarySearch Socratic Companion."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import db
from app.concept_card import PRACTICE_ARRAY, PRACTICE_TARGET
from app.config import get_settings
from app.models import (
    HealthResponse,
    RunDetailResponse,
    TurnRequest,
    TurnResponse,
)
from app.state_machine import RunCompletedError, RunNotFoundError, process_learner_turn

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if not getattr(app.state, "db_path", None):
        app.state.db_path = settings.database_path
    db.init_db(app.state.db_path)
    yield


app = FastAPI(
    title="BinarySearch Socratic Companion",
    description='Socratic AI tutor ("Teach, Don\'t Tell") for Binary Search.',
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _db_path(request: Request) -> str:
    path = getattr(request.app.state, "db_path", None)
    if not path:
        path = get_settings().database_path
        request.app.state.db_path = path
        db.init_db(path)
    return path


@app.get("/", include_in_schema=False)
async def serve_index() -> FileResponse:
    """Serve the single-page web UI."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Health check endpoint."""
    settings = get_settings()
    has_key = bool(
        settings.gemini_api_key
        and settings.gemini_api_key != "your_gemini_api_key_here"
    )
    return HealthResponse(
        status="ok",
        model=settings.gemini_model,
        has_api_key=has_key,
    )


@app.post("/api/runs", response_model=RunDetailResponse, status_code=201)
async def start_new_run(request: Request) -> RunDetailResponse:
    """Start a fresh tutoring run with reset counters and welcome message."""
    path = _db_path(request)
    db.init_db(path)
    run = db.create_run(path)
    messages = db.get_messages(path, run.id)
    return RunDetailResponse(
        run=run,
        messages=messages,
        practice_array=PRACTICE_ARRAY,
        practice_target=PRACTICE_TARGET,
    )


@app.get("/api/runs/{run_id}", response_model=RunDetailResponse)
async def get_run_detail(run_id: str, request: Request) -> RunDetailResponse:
    """Retrieve a run's current state and message history."""
    path = _db_path(request)
    run = db.get_run(path, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")
    messages = db.get_messages(path, run_id)
    return RunDetailResponse(
        run=run,
        messages=messages,
        practice_array=PRACTICE_ARRAY,
        practice_target=PRACTICE_TARGET,
    )


@app.post("/api/runs/{run_id}/turn", response_model=TurnResponse)
async def submit_turn(
    run_id: str,
    payload: TurnRequest,
    request: Request,
) -> TurnResponse:
    """Submit a learner turn or explicit Show Solution action."""
    path = _db_path(request)
    try:
        return process_learner_turn(
            db_path=path,
            run_id=run_id,
            message=payload.message,
            action=payload.action,
        )
    except RunNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RunCompletedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

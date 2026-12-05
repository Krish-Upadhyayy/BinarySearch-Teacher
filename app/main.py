"""FastAPI application entrypoint for BinarySearch Socratic Companion."""

from __future__ import annotations

import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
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
RATE_LIMIT_WINDOW_SECONDS = 60
RATE_LIMIT_MAX_REQUESTS = 40
_rate_buckets: dict[str, deque[float]] = defaultdict(deque)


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

app.add_middleware(GZipMiddleware, minimum_size=500)


@app.middleware("http")
async def add_security_headers(request: Request, call_next) -> Response:
    """Attach defensive HTTP security headers to every response."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self'; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none';"
    )
    return response


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _db_path(request: Request) -> str:
    path = getattr(request.app.state, "db_path", None)
    if not path:
        path = get_settings().database_path
        request.app.state.db_path = path
        db.init_db(path)
    return path


def _validate_run_id(run_id: str) -> None:
    """Reject malformed run IDs early before querying SQLite."""
    try:
        uuid.UUID(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid run ID format.") from exc


def _enforce_rate_limit(request: Request) -> None:
    """Apply lightweight per-IP sliding-window rate limiting on turn submissions."""
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    bucket = _rate_buckets[client_ip]
    cutoff = now - RATE_LIMIT_WINDOW_SECONDS
    while bucket and bucket[0] < cutoff:
        bucket.popleft()
    if len(bucket) >= RATE_LIMIT_MAX_REQUESTS:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please wait a moment before submitting another turn.",
        )
    bucket.append(now)


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    """Serve the single-page web UI."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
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
def start_new_run(request: Request) -> RunDetailResponse:
    """Start a fresh tutoring run with reset counters and welcome message."""
    path = _db_path(request)
    if not getattr(request.app.state, "db_initialized_for", None) == path:
        db.init_db(path)
        request.app.state.db_initialized_for = path
    run = db.create_run(path)
    messages = db.get_messages(path, run.id)
    return RunDetailResponse(
        run=run,
        messages=messages,
        practice_array=PRACTICE_ARRAY,
        practice_target=PRACTICE_TARGET,
    )


@app.get("/api/runs/{run_id}", response_model=RunDetailResponse)
def get_run_detail(run_id: str, request: Request) -> RunDetailResponse:
    """Retrieve a run's current state and message history."""
    _validate_run_id(run_id)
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
def submit_turn(
    run_id: str,
    payload: TurnRequest,
    request: Request,
) -> TurnResponse:
    """Submit a learner turn or explicit Show Solution action."""
    _validate_run_id(run_id)
    _enforce_rate_limit(request)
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

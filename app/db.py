"""SQLite persistence layer for runs and messages."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator, Optional

from app.concept_card import WELCOME_MESSAGE
from app.models import MessageOut, RunStateOut


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_connection(db_path: str) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection with foreign keys and busy timeout enabled."""
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str) -> None:
    """Create runs and messages tables and indexes if they do not exist."""
    with get_connection(db_path) as conn:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
                id TEXT PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'active',
                turn_count INTEGER NOT NULL DEFAULT 0,
                hint_count INTEGER NOT NULL DEFAULT 0,
                clarification_used INTEGER NOT NULL DEFAULT 0,
                hints_given_json TEXT NOT NULL DEFAULT '[]',
                misconceptions_json TEXT NOT NULL DEFAULT '[]',
                understanding_label TEXT,
                understanding_explanation TEXT,
                next_step TEXT,
                is_fallback INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                turn_number INTEGER NOT NULL DEFAULT 0,
                role TEXT NOT NULL,
                message_type TEXT NOT NULL,
                content TEXT NOT NULL,
                is_fallback INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_messages_run_id ON messages(run_id, id);
            """
        )


def _row_to_run(row: sqlite3.Row) -> RunStateOut:
    return RunStateOut(
        id=row["id"],
        status=row["status"],
        turn_count=row["turn_count"],
        hint_count=row["hint_count"],
        clarification_used=row["clarification_used"],
        hints_given=json.loads(row["hints_given_json"]),
        misconceptions=json.loads(row["misconceptions_json"]),
        understanding_label=row["understanding_label"],
        understanding_explanation=row["understanding_explanation"],
        next_step=row["next_step"],
        is_fallback=bool(row["is_fallback"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_message(row: sqlite3.Row) -> MessageOut:
    return MessageOut(
        id=row["id"],
        run_id=row["run_id"],
        turn_number=row["turn_number"],
        role=row["role"],
        message_type=row["message_type"],
        content=row["content"],
        is_fallback=bool(row["is_fallback"]),
        created_at=row["created_at"],
    )


def create_run(db_path: str) -> RunStateOut:
    """Create a fresh active run with an initial tutor welcome message."""
    run_id = str(uuid.uuid4())
    now = _utc_now()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO runs (
                id, status, turn_count, hint_count, clarification_used,
                hints_given_json, misconceptions_json,
                understanding_label, understanding_explanation, next_step,
                is_fallback, created_at, updated_at
            ) VALUES (?, 'active', 0, 0, 0, '[]', '[]', NULL, NULL, NULL, 0, ?, ?)
            """,
            (run_id, now, now),
        )
        conn.execute(
            """
            INSERT INTO messages (run_id, turn_number, role, message_type, content, is_fallback, created_at)
            VALUES (?, 0, 'tutor', 'welcome', ?, 0, ?)
            """,
            (run_id, WELCOME_MESSAGE, now),
        )
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    return _row_to_run(row)


def get_run(db_path: str, run_id: str) -> Optional[RunStateOut]:
    """Fetch a run by ID, or None if not found."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    return _row_to_run(row) if row else None


def get_messages(db_path: str, run_id: str) -> list[MessageOut]:
    """Fetch all messages for a run ordered chronologically."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE run_id = ? ORDER BY id ASC",
            (run_id,),
        ).fetchall()
    return [_row_to_message(r) for r in rows]


def add_message(
    db_path: str,
    run_id: str,
    turn_number: int,
    role: str,
    message_type: str,
    content: str,
    is_fallback: bool = False,
) -> MessageOut:
    """Insert a new message into a run."""
    now = _utc_now()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO messages (run_id, turn_number, role, message_type, content, is_fallback, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (run_id, turn_number, role, message_type, content, int(is_fallback), now),
        )
        row = conn.execute("SELECT * FROM messages WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _row_to_message(row)


def get_run_with_messages(
    db_path: str, run_id: str
) -> tuple[Optional[RunStateOut], list[MessageOut]]:
    """Fetch a run and its chronological messages in a single database connection."""
    with get_connection(db_path) as conn:
        run_row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if run_row is None:
            return None, []
        msg_rows = conn.execute(
            "SELECT * FROM messages WHERE run_id = ? ORDER BY id ASC",
            (run_id,),
        ).fetchall()
    return _row_to_run(run_row), [_row_to_message(r) for r in msg_rows]


def save_turn_atomically(
    db_path: str,
    run_id: str,
    *,
    turn_number: int,
    learner_content: str,
    tutor_message_type: str,
    tutor_content: str,
    tutor_is_fallback: bool,
    status: str,
    hint_count: int,
    clarification_used: int,
    hints_given: list[str],
    misconceptions: list[str],
    understanding_label: Optional[str],
    understanding_explanation: Optional[str],
    next_step: Optional[str],
    run_is_fallback: bool,
) -> tuple[RunStateOut, list[MessageOut]]:
    """Persist learner message, tutor reply, and updated run state in one atomic transaction."""
    now = _utc_now()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO messages (run_id, turn_number, role, message_type, content, is_fallback, created_at)
            VALUES (?, ?, 'learner', 'attempt', ?, 0, ?)
            """,
            (run_id, turn_number, learner_content, now),
        )
        conn.execute(
            """
            INSERT INTO messages (run_id, turn_number, role, message_type, content, is_fallback, created_at)
            VALUES (?, ?, 'tutor', ?, ?, ?, ?)
            """,
            (run_id, turn_number, tutor_message_type, tutor_content, int(tutor_is_fallback), now),
        )
        conn.execute(
            """
            UPDATE runs
            SET status = ?,
                turn_count = ?,
                hint_count = ?,
                clarification_used = ?,
                hints_given_json = ?,
                misconceptions_json = ?,
                understanding_label = ?,
                understanding_explanation = ?,
                next_step = ?,
                is_fallback = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                status,
                turn_number,
                hint_count,
                clarification_used,
                json.dumps(hints_given),
                json.dumps(misconceptions),
                understanding_label,
                understanding_explanation,
                next_step,
                int(run_is_fallback),
                now,
                run_id,
            ),
        )
        run_row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        msg_rows = conn.execute(
            "SELECT * FROM messages WHERE run_id = ? ORDER BY id ASC",
            (run_id,),
        ).fetchall()
    return _row_to_run(run_row), [_row_to_message(r) for r in msg_rows]


def update_run(
    db_path: str,
    run_id: str,
    *,
    status: str,
    turn_count: int,
    hint_count: int,
    clarification_used: int,
    hints_given: list[str],
    misconceptions: list[str],
    understanding_label: Optional[str],
    understanding_explanation: Optional[str],
    next_step: Optional[str],
    is_fallback: bool,
) -> RunStateOut:
    """Persist updated run state."""
    now = _utc_now()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE runs
            SET status = ?,
                turn_count = ?,
                hint_count = ?,
                clarification_used = ?,
                hints_given_json = ?,
                misconceptions_json = ?,
                understanding_label = ?,
                understanding_explanation = ?,
                next_step = ?,
                is_fallback = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                status,
                turn_count,
                hint_count,
                clarification_used,
                json.dumps(hints_given),
                json.dumps(misconceptions),
                understanding_label,
                understanding_explanation,
                next_step,
                int(is_fallback),
                now,
                run_id,
            ),
        )
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    return _row_to_run(row)

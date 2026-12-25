"""db.py - SQLite setup and data-access helpers for CropSage (Twinkle / Week 1).

Every read/write that touches user data takes a user_id, so the API layer can enforce
strict per-user isolation simply by passing the logged-in user's id.

Usage:
    from db import init_db
    init_db()          # call once at FastAPI startup
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from typing import Iterator, Optional

from models import Detection, Recommendation, User

DB_PATH = os.getenv("CROPSAGE_DB", "data/cropsage.db")
LOW_CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.70"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    google_sub         TEXT NOT NULL UNIQUE,          -- Google's stable user id
    email              TEXT NOT NULL,
    name               TEXT NOT NULL,
    picture            TEXT,
    preferred_language TEXT NOT NULL DEFAULT 'en' CHECK (preferred_language IN ('en', 'hi')),
    created_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS detections (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    image_path     TEXT NOT NULL,                      -- e.g. data/uploads/<uuid>.jpg
    crop           TEXT,
    disease        TEXT,
    confidence     REAL CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
    low_confidence INTEGER NOT NULL DEFAULT 0,         -- 1 when confidence < threshold
    created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS recommendations (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    detection_id INTEGER REFERENCES detections(id) ON DELETE SET NULL,
    query        TEXT NOT NULL,
    response     TEXT NOT NULL,
    language     TEXT NOT NULL DEFAULT 'en',
    sources_json TEXT NOT NULL DEFAULT '[]',           -- JSON list of {title, url}
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_detections_user     ON detections(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_recommendations_user ON recommendations(user_id, created_at DESC);
"""


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success, roll back on error, always close."""
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create all tables and indexes if they do not exist (safe to call repeatedly)."""
    with get_connection() as conn:
        conn.executescript(SCHEMA)


# ----------------------------------------------------------------- users
def get_or_create_user(google_sub: str, email: str, name: str,
                       picture: Optional[str] = None) -> User:
    """Used by POST /auth/google after the ID token is verified."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE google_sub = ?", (google_sub,)).fetchone()
        if row is None:
            cur = conn.execute(
                "INSERT INTO users (google_sub, email, name, picture) VALUES (?, ?, ?, ?)",
                (google_sub, email, name, picture),
            )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
        else:  # keep profile fresh
            conn.execute("UPDATE users SET email = ?, name = ?, picture = ? WHERE id = ?",
                         (email, name, picture, row["id"]))
            row = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
        return User.from_row(row)


def get_user(user_id: int) -> Optional[User]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return User.from_row(row) if row else None


def set_preferred_language(user_id: int, language: str) -> None:
    if language not in ("en", "hi"):
        raise ValueError("language must be 'en' or 'hi'")
    with get_connection() as conn:
        conn.execute("UPDATE users SET preferred_language = ? WHERE id = ?", (language, user_id))


# ------------------------------------------------------------ detections
def add_detection(user_id: int, image_path: str, crop: Optional[str],
                  disease: Optional[str], confidence: Optional[float]) -> Detection:
    low = confidence is None or confidence < LOW_CONFIDENCE_THRESHOLD
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO detections (user_id, image_path, crop, disease, confidence, low_confidence) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, image_path, crop, disease, confidence, int(low)),
        )
        row = conn.execute("SELECT * FROM detections WHERE id = ?", (cur.lastrowid,)).fetchone()
        return Detection.from_row(row)


def get_detection(user_id: int, detection_id: int) -> Optional[Detection]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM detections WHERE id = ? AND user_id = ?",
                           (detection_id, user_id)).fetchone()
        return Detection.from_row(row) if row else None


def list_detections(user_id: int, limit: int = 50) -> list[Detection]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM detections WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        return [Detection.from_row(r) for r in rows]


# -------------------------------------------------------- recommendations
def add_recommendation(user_id: int, query: str, response: str, language: str = "en",
                       sources: Optional[list] = None,
                       detection_id: Optional[int] = None) -> Recommendation:
    with get_connection() as conn:
        if detection_id is not None:  # a user may only link their own detection
            owned = conn.execute("SELECT 1 FROM detections WHERE id = ? AND user_id = ?",
                                 (detection_id, user_id)).fetchone()
            if owned is None:
                raise PermissionError("detection does not belong to this user")
        cur = conn.execute(
            "INSERT INTO recommendations (user_id, detection_id, query, response, language, sources_json) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, detection_id, query, response, language, json.dumps(sources or [])),
        )
        row = conn.execute("SELECT * FROM recommendations WHERE id = ?", (cur.lastrowid,)).fetchone()
        return Recommendation.from_row(row)


def list_recommendations(user_id: int, limit: int = 50) -> list[Recommendation]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM recommendations WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        return [Recommendation.from_row(r) for r in rows]


def get_history(user_id: int, limit: int = 50) -> dict:
    """Payload for GET /history: the user's own detections and recommendations only."""
    return {
        "detections": [d.to_dict() for d in list_detections(user_id, limit)],
        "recommendations": [r.to_dict() for r in list_recommendations(user_id, limit)],
    }


if __name__ == "__main__":  # quick self-test:  python db.py
    os.environ.setdefault("CROPSAGE_DB", "data/test_cropsage.db")
    init_db()
    u = get_or_create_user("sub-123", "farmer@example.com", "Test Farmer")
    d = add_detection(u.id, "data/uploads/leaf.jpg", "tomato", "Early blight", 0.62)
    add_recommendation(u.id, "What should I spray?", "Use an approved fungicide...",
                       sources=[{"title": "ICAR advisory", "url": "https://example.org"}],
                       detection_id=d.id)
    print(get_history(u.id))

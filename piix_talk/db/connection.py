"""Where the SQLite file lives, opening it, and the small settings table."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from ..config import DB_PATH


def now(delta: timedelta | None = None) -> str:
    return (datetime.now(UTC) + (delta or timedelta())).isoformat(timespec="seconds")


@contextmanager
def connect():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        yield db
        db.commit()
    finally:
        db.close()


def rows(cursor) -> list[dict]:
    return [dict(r) for r in cursor.fetchall()]


# Settings


def get_setting(key: str, default: str = "") -> str:
    with connect() as db:
        row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with connect() as db:
        db.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def decode(message: dict) -> dict:
    return {**message, "feedback": json.loads(message["feedback"]) if message["feedback"] else None}

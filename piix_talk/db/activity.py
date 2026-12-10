"""Read-only views for the progress page and the session recap."""

from datetime import datetime, timedelta

from .cards import LIVE
from .connection import connect, decode, rows


def activity_version() -> tuple:
    """Changes whenever the progress page's numbers can: a new message, review or saved card."""
    with connect() as db:
        return tuple(
            db.execute(
                "SELECT (SELECT MAX(id) FROM messages), (SELECT MAX(id) FROM reviews), "
                f"(SELECT COUNT(*) FROM phrases WHERE {LIVE}), (SELECT COUNT(*) FROM mistakes WHERE {LIVE})"
            ).fetchone()
        )


def activity() -> dict:
    """Everything the progress page counts: the learner's messages (with who they were talking to), their review
    answers and tries at fixing them, and when each card was saved."""
    with connect() as db:
        messages = [
            decode(m)
            for m in rows(
                db.execute(
                    "SELECT m.created_at, m.content, m.feedback, c.persona, c.channel FROM messages m "
                    "JOIN conversations c ON c.id = m.conversation_id WHERE m.role = 'user' ORDER BY m.id"
                )
            )
        ]
        reviews = rows(
            db.execute(
                "SELECT at, source FROM reviews WHERE source IN ('review', 'review_fix', 'chat_fix') ORDER BY at"
            )
        )
        saved = [
            r[0]
            for r in db.execute(
                f"SELECT created_at FROM phrases WHERE {LIVE} UNION ALL SELECT created_at FROM mistakes WHERE {LIVE}"
            )
        ]
        # Each grammar mistake card with when it was first made and when it was made again, for "do old mistakes
        # come back": a message names its card (card_id), and a card remembers the last time it was made.
        mistakes = rows(db.execute("SELECT id, wrong, right, created_at, times, last_seen_at FROM mistakes"))
    return {"messages": messages, "reviews": reviews, "saved": saved, "mistakes": mistakes}


def last_session(gap: timedelta = timedelta(minutes=30)) -> tuple[str, str] | None:
    """When the learner's latest study session started and ended: their latest run of messages with no break
    longer than `gap`. A page reload or a restart does not end it; stopping for a while does."""
    with connect() as db:
        times = [
            r["created_at"]
            for r in db.execute("SELECT created_at FROM messages WHERE role = 'user' ORDER BY id DESC LIMIT 1000")
        ]
    if not times:
        return None
    start = times[0]
    for earlier in times[1:]:
        if datetime.fromisoformat(start) - datetime.fromisoformat(earlier) > gap:
            break
        start = earlier
    return start, times[0]


def session_recap(since: str) -> dict:
    """What happened since the learner started this session: their messages, the mistakes and phrases it
    brought, and the patterns they looked at."""
    with connect() as db:
        messages = [
            decode(m)
            for m in rows(
                db.execute("SELECT * FROM messages WHERE role = 'user' AND created_at >= ? ORDER BY id", (since,))
            )
        ]
        mistakes = rows(
            db.execute(
                "SELECT id, category, wrong, right, explain, times FROM mistakes "
                "WHERE checked >= 0 AND last_seen_at >= ? ORDER BY times DESC, id",
                (since,),
            )
        )
        phrases = rows(
            db.execute(f"SELECT id, vi, en FROM phrases WHERE {LIVE} AND last_seen_at >= ? ORDER BY id", (since,))
        )
    return {"messages": messages, "mistakes": mistakes, "phrases": phrases}

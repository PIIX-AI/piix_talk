"""The review schedule: what is due today, grading a card, and the log of every practice event."""

from datetime import timedelta
from itertools import zip_longest

from .cards import CARDS, LIVE, MISTAKE_CARD, PHRASE_CARD, REVIEW_TABLES
from .connection import connect, now, rows

# Spaced repetition: a card in box N comes back after REVIEW_DAYS[N] days once remembered.
REVIEW_DAYS = [0, 1, 3, 7, 14, 30, 60]


MASTERED_BOX = 4


# Review


# One review session is short: a few cards done well beat a backlog nobody finishes.
SESSION_SIZE = 5


# Cards never reviewed yet that may start each day. Chat saves cards faster than anyone can learn them (a long
# session can save a hundred); without a cap, new cards bury the ones already being learned, which are due on a
# schedule and the reason the schedule works. The rest wait, oldest first, for the next days.
NEW_PER_DAY = 10


NEW = "x.reviewed_at IS NULL"


def new_allowed(db, since: str) -> int:
    """New cards that may still start today (since: the learner's midnight): the daily allowance less the cards
    reviewed for the first time since then. Without a day, the whole allowance."""
    if not since:
        return NEW_PER_DAY
    started = db.execute(
        "SELECT COUNT(*) FROM (SELECT MIN(at) AS first FROM reviews WHERE source NOT IN ('review_fix', 'chat_fix') "
        "GROUP BY kind, card_id) WHERE first >= ?",
        (since,),
    ).fetchone()[0]
    return max(0, NEW_PER_DAY - started)


def review_summary(since: str = "") -> dict:
    """Counts per kind, and what is due today: every card already being learned, and new cards up to the day's
    allowance (new_waiting is the rest)."""
    ts = now()
    with connect() as db:
        out = {"session_size": SESSION_SIZE, "new_per_day": NEW_PER_DAY}
        for kind, table in REVIEW_TABLES.items():
            row = db.execute(
                f"SELECT COUNT(*) AS total, "
                f"COALESCE(SUM(due_at <= ? AND NOT {NEW}), 0) AS due, "
                f"COALESCE(SUM(due_at <= ? AND {NEW}), 0) AS new, "
                f"COALESCE(SUM(box >= ?), 0) AS mastered, "
                f"MIN(CASE WHEN due_at > ? THEN due_at END) AS next_due_at FROM {table} x WHERE {LIVE}",
                (ts, ts, MASTERED_BOX, ts),
            ).fetchone()
            out[kind] = dict(row)
        allowed = new_allowed(db, since)
    new = out["phrase"]["new"] + out["mistake"]["new"]
    out["due"] = out["phrase"]["due"] + out["mistake"]["due"] + min(new, allowed)
    out["new_waiting"] = max(0, new - allowed)
    return out


def review_queue(since: str, limit: int = SESSION_SIZE) -> list[dict]:
    """The next session: cards already being learned first (mistakes the learner keeps making before the rest),
    then new cards while the day's allowance lasts."""
    ts = now()
    with connect() as db:
        learning = due_cards(db, ts, False, limit)
        allowed = new_allowed(db, since)
        if len(learning) >= limit:
            return learning
        return learning + due_cards(db, ts, True, min(limit - len(learning), allowed))


def due_cards(db, ts: str, new: bool, count: int) -> list[dict]:
    """Up to `count` cards due by `ts`, new ones or ones already being learned, the two kinds mixed."""
    which = NEW if new else f"NOT {NEW}"
    mistakes = rows(
        db.execute(
            # The learner's full sentence gives the mistake its context (e.g. a past-time word).
            f"{MISTAKE_CARD} WHERE x.{LIVE} AND {which} AND x.due_at <= ? ORDER BY x.times DESC, x.due_at LIMIT ?",
            (ts, count),
        )
    )
    phrases = rows(
        db.execute(f"{PHRASE_CARD} WHERE {LIVE} AND {which} AND due_at <= ? ORDER BY due_at LIMIT ?", (ts, count))
    )
    return interleave(mistakes, phrases)[:count]


def interleave(mistakes: list[dict], phrases: list[dict]) -> list[dict]:
    """Alternate the two kinds so a session mixes corrections and vocabulary."""
    return [card for pair in zip_longest(mistakes, phrases) for card in pair if card]


def get_review_item(kind: str, item_id: int) -> dict | None:
    column = "en" if kind == "phrase" else "right"
    prompt = "vi" if kind == "phrase" else "wrong"
    with connect() as db:
        row = db.execute(
            f"SELECT id, box, {prompt} AS prompt, {column} AS answer FROM {REVIEW_TABLES[kind]} WHERE id = ?",
            (item_id,),
        ).fetchone()
    return dict(row) if row else None


def grade_review(kind: str, item_id: int, grade: str, source: str = "review") -> dict | None:
    item = get_review_item(kind, item_id)
    if not item:
        return None
    if grade == "again":
        box, due = 0, now(timedelta(minutes=10))
    elif grade == "hard":
        box = max(item["box"], 1)
        due = now(timedelta(days=1))
    else:
        box = min(item["box"] + 1, len(REVIEW_DAYS) - 1)
        due = now(timedelta(days=REVIEW_DAYS[box]))
    ts = now()
    with connect() as db:
        db.execute(
            f"UPDATE {REVIEW_TABLES[kind]} SET box = ?, due_at = ?, reviewed_at = ? WHERE id = ?",
            (box, due, ts, item_id),
        )
        log_review(db, kind, item_id, grade, source, ts)
    return {"box": box, "due_at": due}


def log_review(db, kind: str, card_id: int, grade: str, source: str, ts: str) -> None:
    db.execute(
        "INSERT INTO reviews (kind, card_id, grade, at, source) VALUES (?, ?, ?, ?, ?)",
        (kind, card_id, grade, ts, source),
    )


def review_items(kind: str, ids: list[int]) -> list[dict]:
    """Specific cards in review form, e.g. for the quiz at the end of a session."""
    if not ids:
        return []
    marks = ",".join("?" * len(ids))
    with connect() as db:
        return rows(db.execute(f"{CARDS[kind]} WHERE x.id IN ({marks}) AND x.{LIVE}", ids))


# Progress


def log_chat_fix(message_id: int, grade: str) -> None:
    """A try at fixing a chat message ("fix"), or a look at its answer ("show"): practice time for the progress page,
    on the day it happened."""
    with connect() as db:
        log_review(db, "message", message_id, grade, "chat_fix", now())


def log_review_fix(kind: str, card_id: int) -> None:
    """A try at fixing a wrong review answer: practice for the progress page, not a review of the card."""
    with connect() as db:
        log_review(db, kind, card_id, "fix", "review_fix", now())


def reviews_since(since: str) -> int:
    """Cards reviewed in review sessions since a time (the learner's own fixes in chat are not review sessions)."""
    with connect() as db:
        return db.execute("SELECT COUNT(*) FROM reviews WHERE source = 'review' AND at >= ?", (since,)).fetchone()[0]


# Practice targets and the session recap


def practice_targets(limit: int = 2) -> list[dict]:
    """Phrases worth bringing back into a conversation: learnt but not yet mastered, short enough to use in a
    sentence, not a pattern with [slots], and already checked by the model. The ones due soonest first."""
    with connect() as db:
        return rows(
            db.execute(
                "SELECT id, vi, en FROM phrases WHERE checked = 1 AND box < ? AND en NOT LIKE '%[%' "
                "AND length(en) - length(replace(en, ' ', '')) BETWEEN 1 AND 5 ORDER BY due_at LIMIT ?",
                (MASTERED_BOX, limit),
            )
        )

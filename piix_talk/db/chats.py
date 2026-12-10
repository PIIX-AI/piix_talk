"""Conversations and their messages, per thread: a direct message with one person or a group channel."""

import json

from .connection import connect, decode, now, rows

# Conversations


def create_conversation(kind: str, key: str, register: str, topic: str, targets: list[dict]) -> int:
    ts = now()
    with connect() as db:
        cur = db.execute(
            "INSERT INTO conversations (scenario, register, topic, created_at, updated_at, targets, "
            f"{THREAD_COLUMNS[kind]}) VALUES ('', ?, ?, ?, ?, ?, ?)",
            (register, topic, ts, ts, json.dumps(targets), key),
        )
        return cur.lastrowid


def decode_conversation(conv: dict) -> dict:
    return {**conv, "targets": json.loads(conv.get("targets") or "[]")}


def set_targets(conversation_id: int, targets: list[dict]) -> None:
    with connect() as db:
        db.execute("UPDATE conversations SET targets = ? WHERE id = ?", (json.dumps(targets), conversation_id))


# A thread is a person's DM or a group channel: kind is the column that names it.
THREAD_COLUMNS = {"person": "persona", "channel": "channel"}


def thread_page(kind: str, key: str, before: int | None = None, limit: int = 30) -> dict:
    """One page of a thread, returned oldest first: the latest `limit` messages (older than message `before`, when
    given), grouped under their conversations so topics keep their dividers."""
    column = THREAD_COLUMNS[kind]
    older = "AND m.id < ?" if before else ""
    params = (key, before, limit + 1) if before else (key, limit + 1)
    with connect() as db:
        found = rows(
            db.execute(
                f"SELECT m.* FROM messages m JOIN conversations c ON c.id = m.conversation_id "
                f"WHERE c.{column} = ? {older} ORDER BY m.id DESC LIMIT ?",
                params,
            )
        )
        # One row past the page says whether there is more.
        has_more = len(found) > limit
        found = [decode(m) for m in reversed(found[:limit])]
        ids = list(dict.fromkeys(m["conversation_id"] for m in found))
        marks = ",".join("?" * len(ids))
        by_id = {
            c["id"]: {**decode_conversation(c), "messages": []}
            for c in rows(db.execute(f"SELECT * FROM conversations WHERE id IN ({marks})", ids))
        }
    for m in found:
        by_id[m["conversation_id"]]["messages"].append(m)
    return {"conversations": [by_id[i] for i in ids], "has_more": has_more}


def mark_read(kind: str, key: str) -> None:
    with connect() as db:
        db.execute(
            "INSERT INTO reads (thread, read_at) VALUES (?, ?) "
            "ON CONFLICT(thread) DO UPDATE SET read_at = excluded.read_at",
            (f"{kind}:{key}", now()),
        )


def unread_counts(learner: str = "") -> dict:
    """Messages from others since the learner last read each thread, keyed "person:sam", "channel:team", and how
    many of them tag the learner by name."""
    query = " UNION ALL ".join(
        f"SELECT '{kind}:' || c.{column} AS thread, COUNT(*) AS n, SUM(instr(lower(m.content), ?) > 0) AS tags "
        # CROSS JOIN keeps SQLite's join order: conversations first, so threads read since their last update are
        # skipped before their messages are looked at (it otherwise scans every assistant message ever written).
        f"FROM conversations c LEFT JOIN reads r ON r.thread = '{kind}:' || c.{column} "
        f"CROSS JOIN messages m ON m.conversation_id = c.id "
        f"WHERE c.{column} != '' AND c.updated_at > COALESCE(r.read_at, '') "
        f"AND m.role = 'assistant' AND m.created_at > COALESCE(r.read_at, '') "
        f"GROUP BY thread"
        for kind, column in THREAD_COLUMNS.items()
    )
    # Without a name there is no tag to count: instr() with NULL counts nothing.
    tag = f"@{learner}".lower() if learner else None
    with connect() as db:
        found = rows(db.execute(query, (tag,) * len(THREAD_COLUMNS)))
    return {
        "counts": {r["thread"]: r["n"] for r in found},
        "mentions": {r["thread"]: r["tags"] for r in found if r["tags"]},
    }


def latest_conversation(kind: str, key: str) -> dict | None:
    with connect() as db:
        row = db.execute(
            f"SELECT id FROM conversations WHERE {THREAD_COLUMNS[kind]} = ? ORDER BY id DESC LIMIT 1", (key,)
        ).fetchone()
    return get_conversation(row["id"]) if row else None


def recent_topics(kind: str, key: str, limit: int = 3) -> list[str]:
    with connect() as db:
        found = db.execute(
            f"SELECT topic FROM conversations WHERE {THREAD_COLUMNS[kind]} = ? ORDER BY id DESC LIMIT ?", (key, limit)
        )
        return [r["topic"] for r in found]


def last_user_message() -> dict | None:
    """The learner's latest message and the thread it was in, for the ping scheduler."""
    with connect() as db:
        row = db.execute(
            "SELECT m.created_at, m.conversation_id, c.persona, c.channel FROM messages m JOIN conversations c "
            "ON c.id = m.conversation_id WHERE m.role = 'user' ORDER BY m.id DESC LIMIT 1"
        ).fetchone()
    return dict(row) if row else None


def conversation_register(conversation_id: int) -> str:
    with connect() as db:
        row = db.execute("SELECT register FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
    return row["register"] if row else ""


def get_conversation(conversation_id: int) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        if not row:
            return None
        conv = decode_conversation(dict(row))
        conv["messages"] = [
            decode(m)
            for m in rows(
                db.execute("SELECT * FROM messages WHERE conversation_id = ? ORDER BY id", (conversation_id,))
            )
        ]
    return conv


def add_message(conversation_id: int, role: str, content: str, feedback: dict | None = None, speaker: str = "") -> int:
    ts = now()
    with connect() as db:
        cur = db.execute(
            "INSERT INTO messages (conversation_id, role, content, feedback, created_at, speaker) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (conversation_id, role, content, json.dumps(feedback) if feedback else None, ts, speaker),
        )
        db.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (ts, conversation_id))
        return cur.lastrowid


def update_feedback(message_id: int, **fields) -> dict:
    """Merge fields into a message's feedback and return the result."""
    with connect() as db:
        row = db.execute("SELECT feedback FROM messages WHERE id = ?", (message_id,)).fetchone()
        feedback = {**json.loads(row["feedback"] or "{}"), **fields}
        db.execute("UPDATE messages SET feedback = ? WHERE id = ?", (json.dumps(feedback), message_id))
    return feedback


def set_feedback(message_id: int, feedback: dict) -> None:
    with connect() as db:
        db.execute("UPDATE messages SET feedback = ? WHERE id = ?", (json.dumps(feedback), message_id))


def chat_before(message_id: int, limit: int = 3) -> tuple[dict, list[dict]] | None:
    """A message's conversation (without its messages) and the last lines of the chat up to the message."""
    with connect() as db:
        conv = db.execute(
            "SELECT c.* FROM conversations c JOIN messages m ON m.conversation_id = c.id WHERE m.id = ?", (message_id,)
        ).fetchone()
        if not conv:
            return None
        lines = rows(
            db.execute(
                "SELECT role, content, speaker FROM messages WHERE conversation_id = ? AND id <= ? ORDER BY id DESC "
                "LIMIT ?",
                (conv["id"], message_id, limit),
            )
        )
    return dict(conv), lines[::-1]


def get_message(message_id: int) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    return decode(dict(row)) if row else None

"""The tables, the columns added since (migrated on every start), and reshaping old rows."""

import json

from ..text import without_fix
from .cards import EXAMPLES_VERSION, REVIEW_TABLES, mistake_key
from .chats import THREAD_COLUMNS
from .connection import DB_PATH, connect, now

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY,
    scenario TEXT NOT NULL,
    register TEXT NOT NULL,
    topic TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    feedback TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS phrases (
    id INTEGER PRIMARY KEY,
    vi TEXT NOT NULL,
    en TEXT NOT NULL,
    times INTEGER NOT NULL DEFAULT 1,
    conversation_id INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    UNIQUE (vi, en)
);
CREATE TABLE IF NOT EXISTS mistakes (
    id INTEGER PRIMARY KEY,
    category TEXT NOT NULL,
    wrong TEXT NOT NULL,
    right TEXT NOT NULL,
    explain TEXT NOT NULL,
    conversation_id INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
    message_id INTEGER REFERENCES messages(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reads (
    thread TEXT PRIMARY KEY,
    read_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    card_id INTEGER NOT NULL,
    grade TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS reviews_at ON reviews (at);
"""


# Columns added after the first version, so older databases get them too: a conversation belongs to a person's DM
# (persona) or a group channel; an assistant message says who wrote it (speaker); review cards carry their spaced
# repetition box and due date, and a mistake its checked review card.
COLUMNS = {
    # source: "review" for a review answer, "retry" for the learner fixing a chat mistake themselves (it grades the
    # card), "review_fix" for a try at fixing a wrong review answer and "chat_fix" for a try at (or a look at the answer
    # of) a chat mistake, by message id (practice time only).
    "reviews": {"source": "TEXT NOT NULL DEFAULT 'review'"},
    # targets: phrases the learner is practising, which the other side steers the topic towards (JSON list).
    "conversations": {
        "persona": "TEXT NOT NULL DEFAULT ''",
        "channel": "TEXT NOT NULL DEFAULT ''",
        "targets": "TEXT NOT NULL DEFAULT '[]'",
    },
    "messages": {"speaker": "TEXT NOT NULL DEFAULT ''"},
    # context: where the phrase came up (JSON: a label and the last chat lines), shown when reviewing it.
    # checked: 1 once the model made the card right and short, -1 if it was not worth a card.
    # examples: the card's sentence pattern and examples in other situations (JSON), made once when first needed.
    "phrases": {
        "checked": "INTEGER NOT NULL DEFAULT 0",
        "examples": "TEXT NOT NULL DEFAULT ''",
        "box": "INTEGER NOT NULL DEFAULT 0",
        "due_at": "TEXT",
        "reviewed_at": "TEXT",
        "context": "TEXT NOT NULL DEFAULT ''",
    },
    # times: how often the learner made this same mistake; last_seen_at: when they last made it.
    "mistakes": {
        "box": "INTEGER NOT NULL DEFAULT 0",
        "due_at": "TEXT",
        "sentence": "TEXT NOT NULL DEFAULT ''",
        "fixed_sentence": "TEXT NOT NULL DEFAULT ''",
        "checked": "INTEGER NOT NULL DEFAULT 0",
        "times": "INTEGER NOT NULL DEFAULT 1",
        "last_seen_at": "TEXT",
        "reviewed_at": "TEXT",
        # sorted: an old coarse kind ("grammar") was already sent to get a fine one.
        "sorted": "INTEGER NOT NULL DEFAULT 0",
        "examples": "TEXT NOT NULL DEFAULT ''",
        # also_right: other correct fixes of the same part (JSON list), so the learner is right with them too.
        "also_right": "TEXT NOT NULL DEFAULT '[]'",
        # scene: the chat up to the message (JSON, like a phrase's context), so the card is checked knowing what the
        # learner was answering.
        "scene": "TEXT NOT NULL DEFAULT ''",
    },
}


INDEXES = """
CREATE INDEX IF NOT EXISTS messages_conversation ON messages (conversation_id, id);
CREATE INDEX IF NOT EXISTS messages_role ON messages (role, id);
CREATE INDEX IF NOT EXISTS conversations_persona ON conversations (persona);
CREATE INDEX IF NOT EXISTS conversations_channel ON conversations (channel);
"""


def init() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        had_reads = db.execute("SELECT 1 FROM sqlite_master WHERE name = 'reads'").fetchone()
        had_reviews = db.execute("SELECT 1 FROM sqlite_master WHERE name = 'reviews'").fetchone()
        db.executescript(SCHEMA)
        for table, wanted in COLUMNS.items():
            have = {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}
            for name, kind in wanted.items():
                if name not in have:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
        db.executescript(INDEXES)
        for table in REVIEW_TABLES.values():
            db.execute(f"UPDATE {table} SET due_at = created_at WHERE due_at IS NULL")
        db.execute("UPDATE mistakes SET last_seen_at = created_at WHERE last_seen_at IS NULL")
        if not had_reads:
            # Everything before read tracking counts as read.
            for kind, column in THREAD_COLUMNS.items():
                db.execute(
                    f"INSERT OR IGNORE INTO reads (thread, read_at) SELECT DISTINCT '{kind}:' || {column}, ? "
                    f"FROM conversations WHERE {column} != ''",
                    (now(),),
                )
        if not had_reviews:
            # Before the review log, only each card's latest review is known: count that one.
            for kind, table in REVIEW_TABLES.items():
                db.execute(
                    f"INSERT INTO reviews (kind, card_id, grade, at) SELECT '{kind}', id, "
                    f"CASE WHEN box > 0 THEN 'good' ELSE 'again' END, reviewed_at FROM {table} "
                    "WHERE reviewed_at IS NOT NULL"
                )
        upgrade_messages(db)
        merge_duplicate_mistakes(db)
        # Word-form mistakes (excited/exciting) had no kind of their own and went to the catch-all: sort those
        # again, once, now that they have one.
        if not db.execute("SELECT 1 FROM settings WHERE key = 'resort_word_form'").fetchone():
            db.execute("UPDATE mistakes SET sorted = 0 WHERE category = 'grammar'")
            db.execute("INSERT INTO settings (key, value) VALUES ('resort_word_form', 'done')")
        # Examples made before they carried everything the card shows now (the answer's meaning, the structure
        # hint, other ways to say it, a pattern written as a grammar formula) are made again when needed.
        for table in REVIEW_TABLES.values():
            db.execute(
                f"UPDATE {table} SET examples = '' WHERE examples != '' AND examples NOT LIKE ?",
                (f'%"v": {EXAMPLES_VERSION}%',),
            )


def merge_duplicate_mistakes(db) -> None:
    """Cards saved before duplicates were merged on save: fold each repeat into the oldest card, counting it, and
    hide the copies (kept, not deleted)."""
    first = {}
    for row in db.execute("SELECT id, wrong, right, times FROM mistakes WHERE checked >= 0 ORDER BY id").fetchall():
        key = (mistake_key(row["wrong"]), mistake_key(row["right"]))
        if key in first:
            db.execute("UPDATE mistakes SET times = times + ? WHERE id = ?", (row["times"], first[key]))
            db.execute("UPDATE mistakes SET checked = -1 WHERE id = ?", (row["id"],))
        else:
            first[key] = row["id"]


def upgrade_messages(db) -> None:
    """Bring messages saved by older versions to the current shape, so the rest of the app reads one shape:
    DM replies name their speaker, reminders store their burst number, and emoji-only answers are skipped rather
    than failed corrections. Feedback saved before the rule had a hint (the rule without the fixed words, shown while
    the learner fixes the mistake) gets one."""
    db.execute(
        "UPDATE messages SET speaker = (SELECT persona FROM conversations c WHERE c.id = conversation_id) "
        "WHERE role = 'assistant' AND speaker = '' "
        "AND conversation_id IN (SELECT id FROM conversations WHERE persona != '')"
    )
    old = db.execute(
        "SELECT id, content, feedback FROM messages WHERE feedback LIKE '%\"nudge\": true%' "
        "OR (role = 'user' AND feedback LIKE '%\"failed\": true%') "
        "OR (role = 'user' AND feedback LIKE '%\"has_issue\": true%' AND feedback NOT LIKE '%\"hint_vi\"%')"
    )
    for row in old.fetchall():
        feedback = json.loads(row["feedback"])
        if feedback.get("nudge") is True:
            feedback["nudge"] = 1
        if feedback.get("failed") and not any(c.isalpha() for c in row["content"]):
            feedback.pop("failed")
            feedback["skipped"] = True
        note = feedback.get("note") or {}
        if note.get("has_issue") and "hint_vi" not in note:
            note["hint_vi"] = without_fix(note.get("explain_vi", ""), note["wrong"], note["right"])
        db.execute("UPDATE messages SET feedback = ? WHERE id = ?", (json.dumps(feedback), row["id"]))

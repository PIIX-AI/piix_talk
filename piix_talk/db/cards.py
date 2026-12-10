"""Review cards: phrases the learner saved and mistakes from the chat, with their checks, examples and duplicates."""

import json
import sqlite3

from .connection import connect, now, rows

REVIEW_TABLES = {"phrase": "phrases", "mistake": "mistakes"}


# A card's saved examples carry this version; older ones are made again when the card is next shown.
EXAMPLES_VERSION = 5


# Every card is checked by the model once before its first review: 0 not yet, 1 checked, -1 dropped (hidden).
LIVE = "checked >= 0"


# Phrases and mistakes


def save_phrases(conversation_id: int | None, phrases: list[dict], context: str = "", checked: int = 0) -> None:
    """checked=1 for phrases the model has already made right; others are checked before their first review."""
    ts = now()
    with connect() as db:
        for p in phrases:
            vi, en = p["vi"].strip(), p["en"].strip()
            if not vi or not en:
                continue
            db.execute(
                # Needing the phrase again means it is not learned yet: put it back to box 0, in its latest context.
                "INSERT INTO phrases (vi, en, conversation_id, created_at, last_seen_at, due_at, context, checked) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(vi, en) DO UPDATE SET times = times + 1, last_seen_at = excluded.last_seen_at, "
                "box = 0, due_at = excluded.due_at, "
                "context = CASE WHEN excluded.context != '' THEN excluded.context ELSE phrases.context END, "
                "checked = CASE WHEN excluded.checked = 1 THEN 1 ELSE phrases.checked END",
                (vi, en, conversation_id, ts, ts, ts, context, checked),
            )


def phrases_without_context() -> list[dict]:
    with connect() as db:
        return rows(db.execute("SELECT id, vi, en, conversation_id FROM phrases WHERE context = ''"))


def set_phrase_context(phrase_id: int, context: str) -> None:
    with connect() as db:
        db.execute("UPDATE phrases SET context = ? WHERE id = ?", (context, phrase_id))


def message_for_phrase(phrase: dict) -> int | None:
    """The chat message a phrase most likely came from, for phrases saved before contexts were kept: the
    learner's message with its Vietnamese chunk, a reply that is the phrase, or one whose correction has it."""
    vi, en = phrase["vi"].lower(), phrase["en"]
    queries = [
        (
            "SELECT id FROM messages WHERE conversation_id = ? AND role = 'user' AND instr(lower(content), ?) > 0",
            (phrase["conversation_id"], vi),
        ),
        ("SELECT id FROM messages WHERE role = 'assistant' AND content = ?", (en,)),
        ("SELECT id FROM messages WHERE instr(feedback, ?) > 0", (json.dumps(en)[1:-1],)),
        ("SELECT id FROM messages WHERE role = 'assistant' AND instr(lower(content), ?) > 0", (en.lower(),)),
    ]
    with connect() as db:
        for query, params in queries:
            row = db.execute(f"{query} ORDER BY id DESC LIMIT 1", params).fetchone()
            if row:
                return row["id"]
    return None


def mistake_key(text: str) -> str:
    return " ".join("".join(c for c in text.lower() if c.isalnum() or c in " '").split())


def save_mistake(conversation_id: int, message_id: int, note: dict, scene: str = "") -> int:
    """Save a mistake as a review card. Making the same mistake again (same words, same fix) brings its card back
    to the start and counts it, so recurring mistakes come up first, instead of adding a duplicate."""
    ts = now()
    with connect() as db:
        same = live_duplicate(db, "mistakes", MISTAKE_WORDS, mistake_words(note["wrong"], note["right"]))
        if same is not None:
            db.execute(
                "UPDATE mistakes SET times = times + 1, box = 0, due_at = ?, last_seen_at = ?, message_id = ?, "
                "conversation_id = ?, scene = ? WHERE id = ?",
                (ts, ts, message_id, conversation_id, scene, same),
            )
            return same
        cur = db.execute(
            "INSERT INTO mistakes (category, wrong, right, explain, conversation_id, message_id, created_at, due_at, "
            "last_seen_at, scene) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                note["category"],
                note["wrong"],
                note["right"],
                note["explain_vi"],
                conversation_id,
                message_id,
                ts,
                ts,
                ts,
                scene,
            ),
        )
        return cur.lastrowid


def undo_message_mistakes(message_id: int) -> None:
    """Take back the mistakes a message's correction sent to review: a card made only by it goes, a card it
    counted again just loses that count."""
    with connect() as db:
        db.execute("DELETE FROM mistakes WHERE message_id = ? AND times <= 1", (message_id,))
        db.execute("UPDATE mistakes SET times = times - 1 WHERE message_id = ? AND times > 1", (message_id,))


def list_mistakes() -> list[dict]:
    """Mistake cards for the mistakes page, newest first: only what a card shows, not the large JSON columns
    (examples, scene), which made the list megabytes long after a few thousand cards."""
    with connect() as db:
        return rows(
            db.execute(
                "SELECT id, category, wrong, right, explain, times, created_at FROM mistakes "
                "WHERE checked >= 0 ORDER BY id DESC"
            )
        )


# Kinds saved before mistakes were sorted finely; such cards get their fine kind later.
COARSE_KINDS = ("grammar", "tense")


def unsorted_mistakes(limit: int) -> list[dict]:
    with connect() as db:
        return rows(
            db.execute(
                f"SELECT id, wrong, right FROM mistakes WHERE checked >= 0 AND category IN {COARSE_KINDS} "
                "AND sorted = 0 ORDER BY id LIMIT ?",
                (limit,),
            )
        )


def set_mistake_kinds(kinds: dict[int, str], tried: list[int]) -> None:
    """Store fine kinds; every card in the batch is marked sorted, so one the model left out is not asked again."""
    with connect() as db:
        for mistake_id, category in kinds.items():
            db.execute("UPDATE mistakes SET category = ? WHERE id = ?", (category, mistake_id))
        db.executemany("UPDATE mistakes SET sorted = 1 WHERE id = ?", [(i,) for i in tried])


def mistake_stats() -> list[dict]:
    """Mistake kinds by how often the learner made them, most frequent first: their weak points."""
    with connect() as db:
        return rows(
            db.execute(
                "SELECT category, SUM(times) AS count FROM mistakes WHERE checked >= 0 "
                "GROUP BY category ORDER BY count DESC"
            )
        )


def delete_mistake(mistake_id: int) -> None:
    with connect() as db:
        db.execute("DELETE FROM mistakes WHERE id = ?", (mistake_id,))


PHRASE_CARD = (
    "SELECT 'phrase' AS kind, id, box, due_at, vi AS prompt, en AS answer, '' AS explain, '' AS category, "
    "'' AS context, context AS scene, checked, examples, 1 AS times, '' AS sentence, '' AS fixed_sentence, "
    "'' AS natural, '[]' AS also_right FROM phrases x"
)


MISTAKE_CARD = (
    "SELECT 'mistake' AS kind, x.id, x.box, x.due_at, x.wrong AS prompt, x.right AS answer, x.explain, "
    "x.category, COALESCE(m.content, '') AS context, COALESCE(json_extract(m.feedback, '$.natural'), '') AS natural, "
    "x.sentence, x.fixed_sentence, x.checked, x.times, "
    "x.examples, x.also_right, x.scene "
    "FROM mistakes x LEFT JOIN messages m ON m.id = x.message_id"
)


CARDS = {"phrase": PHRASE_CARD, "mistake": MISTAKE_CARD}


def get_card(kind: str, card_id: int) -> dict | None:
    with connect() as db:
        row = db.execute(f"{CARDS[kind]} WHERE x.id = ?", (card_id,)).fetchone()
    return dict(row) if row else None


def set_phrase_checked(phrase_id: int, card: dict | None) -> None:
    """Keep the model's fixed card, or drop a phrase not worth one. If the fixed card already exists as another
    phrase, this one is merged into it the way save_phrases counts a phrase met again."""
    if card is None:
        return drop_card("phrase", phrase_id)
    with connect() as db:
        try:
            db.execute(
                "UPDATE phrases SET vi = ?, en = ?, checked = 1, examples = '' WHERE id = ?",
                (card["vi"], card["en"], phrase_id),
            )
            # The same English with another Vietnamese wording is the same card too.
            merge_duplicate(db, "phrase", phrase_id, "en", mistake_key(card["en"]))
        except sqlite3.IntegrityError:
            db.execute(
                "UPDATE phrases SET times = times + 1, box = 0, due_at = ?, last_seen_at = ?, checked = 1, context = "
                "COALESCE(NULLIF((SELECT context FROM phrases WHERE id = ?), ''), context) WHERE vi = ? AND en = ?",
                (now(), now(), phrase_id, card["vi"], card["en"]),
            )
            db.execute("DELETE FROM phrases WHERE id = ?", (phrase_id,))


def live_duplicate(db, table: str, same: str, key: str, other_than: int = 0) -> int | None:
    """The live card whose words (same: their SQL) are key, matched loosely (case and punctuation aside)."""
    for row in db.execute(f"SELECT id, {same} AS words FROM {table} WHERE {LIVE} AND id != ?", (other_than,)):
        if mistake_key(row["words"]) == key:
            return row["id"]
    return None


# A mistake card's words, as matched for duplicates.
MISTAKE_WORDS = "wrong || ' -> ' || right"


def mistake_words(wrong: str, right: str) -> str:
    return f"{mistake_key(wrong)} {mistake_key(right)}"


def merge_duplicate(db, kind: str, card_id: int, same: str, key: str) -> None:
    """After a check, a card that turned out to be the same as another live one (same words once fixed) is merged
    into the older card: its count added, the earlier of the two due dates kept, and the newer one hidden."""
    table = REVIEW_TABLES[kind]
    other = live_duplicate(db, table, same, key, card_id)
    if other is None:
        return
    keep, gone = sorted((other, card_id))
    db.execute(
        f"UPDATE {table} SET times = times + (SELECT times FROM {table} WHERE id = :gone), "
        f"box = MIN(box, (SELECT box FROM {table} WHERE id = :gone)), "
        f"due_at = MIN(due_at, (SELECT due_at FROM {table} WHERE id = :gone)) WHERE id = :keep",
        {"keep": keep, "gone": gone},
    )
    db.execute(f"UPDATE {table} SET checked = -1 WHERE id = ?", (gone,))


def unchecked_cards(limit: int = 20) -> list[dict]:
    """Cards saved but not checked by the model yet, oldest first."""
    with connect() as db:
        return rows(
            db.execute(
                "SELECT 'mistake' AS kind, id, created_at FROM mistakes WHERE checked = 0 UNION ALL "
                "SELECT 'phrase', id, created_at FROM phrases WHERE checked = 0 ORDER BY created_at LIMIT ?",
                (limit,),
            )
        )


def drop_card(kind: str, card_id: int) -> None:
    """Hide a card from review and its list: not a real mistake, or not worth learning."""
    with connect() as db:
        db.execute(f"UPDATE {REVIEW_TABLES[kind]} SET checked = -1 WHERE id = ?", (card_id,))


def set_card_examples(kind: str, card_id: int, examples: str) -> None:
    with connect() as db:
        db.execute(f"UPDATE {REVIEW_TABLES[kind]} SET examples = ? WHERE id = ?", (examples, card_id))


def set_mistake_checked(mistake_id: int, fields: dict | None) -> None:
    """Store the checked version of a mistake, or hide it (fields=None) when it was not a real mistake."""
    if fields is None:
        return drop_card("mistake", mistake_id)
    with connect() as db:
        db.execute(
            "UPDATE mistakes SET checked = 1, wrong = ?, right = ?, explain = ?, sentence = ?, fixed_sentence = ?, "
            "category = ?, also_right = ?, examples = '' WHERE id = ?",
            (
                fields["wrong"],
                fields["right"],
                fields["explain_vi"],
                fields["sentence"],
                fields["fixed_sentence"],
                fields["category"],
                json.dumps(fields.get("also_right", [])),
                mistake_id,
            ),
        )
        # The check often trims the flagged part ("in next 2 weeks ?" -> "in next 2 weeks"): the same mistake as a
        # card already there is one card.
        merge_duplicate(db, "mistake", mistake_id, MISTAKE_WORDS, mistake_words(fields["wrong"], fields["right"]))

"""Helpers the route modules share: the chosen model, threads and their names, the learner's name and status, and
the chat around a saved phrase."""

import json
import random
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException

from .. import cast, db, llm


async def current_model() -> str:
    chosen = db.get_setting("model")
    if chosen in llm.TESTED_IDS:
        return chosen
    model = llm.default_model(await llm.list_models())
    if not model:
        raise llm.LLMError(
            f"Chưa có model nào đã kiểm tra trong LM Studio. Bấm nút model ở cuối sidebar để tải {llm.DEFAULT_MODEL}."
        )
    return model


# Threads: "person" is a DM with someone from the cast, "channel" a group channel.
THREADS = {"person": cast.PEOPLE, "channel": cast.CHANNELS}


def thread_config(kind: str, key: str) -> dict:
    if kind not in THREADS or key not in THREADS[kind]:
        raise HTTPException(404, "Không có cuộc trò chuyện này")
    return THREADS[kind][key]


async def start_topic(kind: str, key: str, topic: str, ping: bool = False) -> int:
    """Create a conversation whose first messages come from the other side."""
    config = thread_config(kind, key)
    topic = topic or random.choice(config["topics"])
    model = await current_model()
    # Phrases the learner is learning come back as practice targets: the other side steers towards them.
    targets = [{**t, "used": False} for t in db.practice_targets()]
    if kind == "channel":
        replies = await llm.group_opening(model, key, topic, learner_name(), targets)
    else:
        replies = await llm.opening(model, key, topic, targets, ping=ping)
    conversation_id = db.create_conversation(kind, key, config["register"], topic, targets)
    save_replies(conversation_id, replies)
    return conversation_id


def save_replies(conversation_id: int, replies: list[dict], **feedback) -> None:
    for r in replies:
        db.add_message(conversation_id, "assistant", r["reply"], {"reply_vi": r["reply_vi"], **feedback}, r["speaker"])


# The learner's status: while busy or offline nobody pings them. Busy can end by itself after a while.
def current_status() -> dict:
    status = db.get_setting("status", "online")
    until = db.get_setting("status_until", "")
    if status == "busy" and until and datetime.now(UTC) >= datetime.fromisoformat(until):
        status, until = "online", ""
        db.set_setting("status", status)
        db.set_setting("status_until", "")
    return {"status": status, "until": until or None}


def thread_of(conv: dict) -> tuple[str, str] | None:
    if conv["persona"]:
        return "person", conv["persona"]
    if conv["channel"]:
        return "channel", conv["channel"]
    # A conversation from before people and channels existed.
    return None


def thread_name(kind: str, key: str) -> str:
    return THREADS[kind][key]["name"] if kind == "person" else f"#{THREADS[kind][key]['name']}"


def at(iso: str) -> datetime:
    return datetime.fromisoformat(iso)


def stamp(key: str) -> None:
    db.set_setting(key, db.now())


def since(setting: str, wait: timedelta, ctx: dict) -> datetime:
    """When something that last happened at a stored time is due again; never happened means now."""
    last = db.get_setting(setting)
    return at(last) + wait if last else ctx["now"]


def learner_name() -> str:
    return db.get_setting("learner_name", "")


def message_or_404(message_id: int, role: str) -> dict:
    message = db.get_message(message_id)
    if not message or message["role"] != role:
        raise HTTPException(404, "Không tìm thấy tin nhắn")
    return message


def phrase_context(message_id: int) -> str:
    """Where a phrase came up, for its review card: the thread, and the chat up to the message (JSON)."""
    found = db.chat_before(message_id)
    thread = found and thread_of(found[0])
    if not thread:
        return ""
    kind, key = thread
    if kind == "person":
        person = cast.PEOPLE[key]
        label = f"Nhắn riêng với {person['name']} ({person['role']})"
    else:
        label = thread_name(kind, key)
    lines = [{"who": cast.speaker_name(m, "Bạn"), "text": m["content"]} for m in found[1]]
    return json.dumps({"label": label, "lines": lines}, ensure_ascii=False)


def backfill_phrase_contexts() -> None:
    """Phrases saved before contexts were kept get one when their message can still be found. Runs once: later
    phrases without a context (saved from the translate tab or a review card) never had a chat."""
    if db.get_setting("phrase_contexts"):
        return
    db.set_setting("phrase_contexts", "done")
    for phrase in db.phrases_without_context():
        if (message_id := db.message_for_phrase(phrase)) and (context := phrase_context(message_id)):
            db.set_phrase_context(phrase["id"], context)


def scene_lines(context: str) -> list[dict]:
    return json.loads(context)["lines"] if context else []

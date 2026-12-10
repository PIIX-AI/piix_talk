"""Pings: the chat comes to the learner on its own. A reminder in their own conversation after a quiet while, a new
direct message now and then, and channels that keep talking. The client asks for a plan, waits, then runs it."""

import asyncio
import random
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Query

from .. import cast, db, llm
from ..text import tags
from .common import (
    THREADS,
    at,
    current_model,
    current_status,
    learner_name,
    save_replies,
    since,
    stamp,
    start_topic,
    thread_name,
    thread_of,
)
from .schemas import PaceChoice, PingCheck

router = APIRouter()


# Pings: the chat comes to the learner, in three independent ways.
# - Their own conversation: once they have been quiet for a while, its author reminds them about it, a few times
#   at most. Once they close it with a like on the last message, someone else starts a new topic.
# - Colleagues DM them out of the blue now and then, someone they are not talking to right now.
# - Channels move on their own, like a real team chat: every few minutes one they are not looking at carries on
#   with its topic, or starts a new one once the old one has gone cold.
# Each works out when it is due and why, which also tells the learner what comes next. A ping is planned first and
# run second, so the page can show who is typing while the model writes. The page polls while it is open, so
# nothing runs in the background.
# The pace sets the waits in minutes: "fast" suits a short study session, the default.
PACES = {
    "fast": {"idle": 1, "remind": 3, "gap": 3, "dm": 4, "channel": 2},
    "normal": {"idle": 3, "remind": 10, "gap": 10, "dm": 10, "channel": 5},
    "slow": {"idle": 5, "remind": 15, "gap": 20, "dm": 20, "channel": 10},
}


CHANNEL_COLD = timedelta(hours=3)


MAX_REMINDERS = 3


MAX_CHANNEL_UNREAD = 8


MAX_UNREAD_DMS = 2


class Planner:
    """Plans pings one at a time and keeps each plan until the page runs it. A plan the page never runs (the tab
    was closed while someone was typing) is dropped once newer ones push it out."""

    KEEP = 20

    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.plans: dict[str, dict] = {}

    def add(self, plan: dict) -> str:
        plan_id = uuid.uuid4().hex
        self.plans[plan_id] = plan
        # Dicts keep insertion order, so the first keys are the oldest plans.
        for old in list(self.plans)[: -self.KEEP]:
            del self.plans[old]
        return plan_id

    def take(self, plan_id: str) -> dict | None:
        return self.plans.pop(plan_id, None)


planner = Planner()


def current_pace() -> str:
    pace = db.get_setting("pace", "fast")
    return pace if pace in PACES else "fast"


def waits() -> dict[str, timedelta]:
    return {name: timedelta(minutes=minutes) for name, minutes in PACES[current_pace()].items()}


def is_nudge(message: dict) -> bool:
    return bool((message["feedback"] or {}).get("nudge"))


def is_liked(message: dict) -> bool:
    return bool((message["feedback"] or {}).get("liked"))


def ping_context(open_thread: str) -> dict:
    """What every ping decision needs, read once per poll."""
    return {
        "open": open_thread,
        "last": db.last_user_message(),
        "unread": db.unread_counts()["counts"],
        "wait": waits(),
        "now": datetime.now(UTC),
    }


def reminder_state(ctx: dict) -> dict:
    """When the learner's own conversation next writes to them, and what it will do: {"due", "note", "plan"}.
    No "due" means it is waiting on the learner, and "note" says why."""
    w, last = ctx["wait"], ctx["last"]
    if not last:
        return {"due": None, "note": "Nhắn với ai đó trước, rồi họ sẽ nhắn lại bạn."}
    current = db.get_conversation(last["conversation_id"])
    tail = current["messages"][-1]
    thread = thread_of(current)
    quiet_from = at(last["created_at"]) + w["idle"]
    if thread and not is_liked(tail):
        kind, key = thread
        # Each reminder is a burst of messages numbered by the "nudge" field; count bursts since the learner last
        # wrote. The first comes soon after they stop, unless it is already waiting unread; the next ones wait
        # longer.
        reminders = 0
        for m in reversed(current["messages"]):
            if not is_nudge(m):
                break
            reminders = max(reminders, m["feedback"]["nudge"])
        name = thread_name(kind, key)
        if reminders >= MAX_REMINDERS:
            return {
                "due": None,
                "note": f"{name} đã nhắc {MAX_REMINDERS} lần. Trả lời, hoặc bấm 👍 ở tin cuối để kết thúc chủ đề.",
            }
        wait = w["remind"] if reminders or ctx["unread"].get(f"{kind}:{key}") else w["idle"]
        plan = {"action": "nudge", "kind": kind, "key": key, "conversation_id": current["id"], "burst": reminders + 1}
        return {"due": max(at(tail["created_at"]) + wait, quiet_from), "note": f"{name} nhắc lại chủ đề", "plan": plan}

    # Closed with a like (or a conversation from before threads): a new topic from someone else, unless a DM is
    # already waiting unread.
    if any(thread.startswith("person:") for thread in ctx["unread"]):
        return {"due": None, "note": "Đang có tin nhắn riêng chưa đọc."}
    last_ping = db.get_setting("last_ping_at")
    due = max(at(tail["created_at"]) + w["idle"], at(last_ping) + w["gap"] if last_ping else quiet_from)
    skip = {current["persona"], current["channel"], ctx["open"].partition(":")[2]} - {""}
    options = [(kind, key) for kind, configs in THREADS.items() for key in configs if key not in skip]
    return {"due": due, "note": "Một người khác nhắn chủ đề mới", "plan": {"action": "topic", "options": options}}


def dm_state(ctx: dict) -> dict:
    """When someone the learner is not talking to right now DMs them with a new topic."""
    waiting = [key for key in cast.PEOPLE if ctx["unread"].get(f"person:{key}")]
    if len(waiting) >= MAX_UNREAD_DMS:
        return {"due": None, "note": f"Đang có {len(waiting)} tin nhắn riêng chưa đọc."}
    last = ctx["last"]
    busy = {ctx["open"], f"person:{last['persona']}" if last and last["persona"] else ""}
    options = [("person", key) for key in cast.PEOPLE if f"person:{key}" not in busy and key not in waiting]
    if not options:
        return {"due": None, "note": "Đang nói chuyện với mọi người rồi."}
    due = since("last_dm_at", ctx["wait"]["dm"], ctx)
    return {"due": due, "note": "Một đồng nghiệp nhắn riêng cho bạn", "plan": {"action": "dm", "options": options}}


def chatter_state(ctx: dict) -> dict:
    """When a channel the learner is not in next picks up on its own."""
    last = ctx["last"]
    busy = {ctx["open"], f"channel:{last['channel']}" if last and last["channel"] else ""}
    options = [
        ("channel", key)
        for key in cast.CHANNELS
        if f"channel:{key}" not in busy and ctx["unread"].get(f"channel:{key}", 0) < MAX_CHANNEL_UNREAD
    ]
    if not options:
        return {"due": None, "note": "Các kênh đều đang có nhiều tin chưa đọc."}
    due = since("last_chatter_at", ctx["wait"]["channel"], ctx)
    return {"due": due, "note": "Một kênh có tin mới", "plan": {"action": "chatter", "options": options}}


def ping_states(ctx: dict) -> list[dict]:
    return [reminder_state(ctx), dm_state(ctx), chatter_state(ctx)]


def make_plan(state: dict) -> dict:
    """Turn a due state into a concrete plan, picking who writes."""
    plan = state["plan"]
    if plan["action"] == "nudge":
        stamp("last_ping_at")
        return plan
    kind, key = random.choice(plan["options"])
    stamp({"topic": "last_ping_at", "dm": "last_dm_at", "chatter": "last_chatter_at"}[plan["action"]])
    if plan["action"] == "chatter":
        latest = db.latest_conversation(kind, key)
        if (
            latest
            and datetime.now(UTC) - at(latest["updated_at"]) < CHANNEL_COLD
            and not is_liked(latest["messages"][-1])
        ):
            return {"action": "chatter", "kind": kind, "key": key, "conversation_id": latest["id"]}
    return {"action": "topic", "kind": kind, "key": key}


@router.post("/api/pings")
async def plan_ping(body: PingCheck):
    """Decide whether someone writes now, and who; the page shows them typing and then runs the plan."""
    if planner.lock.locked() or current_status()["status"] != "online":
        return {"plan": None}
    async with planner.lock:
        ctx = ping_context(body.open)
        for state in ping_states(ctx):
            if state["due"] and state["due"] <= ctx["now"]:
                plan = make_plan(state)
                plan_id = planner.add(plan)
                nudge = plan["action"] == "nudge"
                return {"plan": {"id": plan_id, "kind": plan["kind"], "key": plan["key"], "nudge": nudge}}
        return {"plan": None}


@router.get("/api/pings/next")
def next_pings(open: str = Query("", max_length=40)):
    """What comes next and when, or what it is waiting on, for the status dialog."""
    status = current_status()
    items = []
    for state in ping_states(ping_context(open)):
        due = state["due"].isoformat(timespec="seconds") if state["due"] else None
        items.append({"note": state["note"], "due": due})
    return {"paused": status["status"] != "online", "pace": current_pace(), "items": items}


@router.put("/api/pace")
def set_pace(body: PaceChoice):
    db.set_setting("pace", body.pace)
    return {"pace": current_pace()}


@router.post("/api/pings/{plan_id}/run")
async def run_ping(plan_id: str):
    # A coworker writing first is nobody's wait: the learner's own messages go before it.
    llm.BACKGROUND.set(True)
    plan = planner.take(plan_id)
    if not plan:
        raise HTTPException(404, "Không có lượt nhắn này")
    kind, key = plan["kind"], plan["key"]
    if plan["action"] == "topic":
        config = THREADS[kind][key]
        recent = set(db.recent_topics(kind, key))
        topics = [t for t in config["topics"] if t not in recent] or config["topics"]
        conversation_id = await start_topic(kind, key, random.choice(topics), ping=True)
    else:
        conv = {**db.get_conversation(plan["conversation_id"]), "learner": learner_name()}
        conversation_id = conv["id"]
        replies = await llm.nudge(await current_model(), conv, chatter=plan["action"] == "chatter")
        save_replies(conversation_id, replies, **({"nudge": plan["burst"]} if plan["action"] == "nudge" else {}))
    conv = db.get_conversation(conversation_id)
    name = learner_name()
    return {
        "conversation": conv,
        "kind": kind,
        "key": key,
        "nudge": plan["action"] == "nudge",
        "mention": any(tags(m["content"], name) for m in conv["messages"][-4:] if m["role"] == "assistant"),
    }

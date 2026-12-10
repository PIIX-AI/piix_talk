"""The chat flows the app runs: opening a topic, nudging a quiet learner, and one turn of the learner's message
with the replies and its correction."""

import asyncio

from ..text import has_words
from .correction import clean_feedback, correction, skipped_feedback
from .group import (
    GROUP_CHATTER,
    GROUP_IDLE,
    addressed_members,
    answer_addressed,
    clean_group,
    clean_reactions,
    ensure_tag,
    group_call,
    wants_tag,
)
from .lmstudio import LLMError, complete_json, is_loaded
from .replies import REPLY_SCHEMA, check_reply, clean_reply, dm_messages, one_question

# The topic is written from the learner's side. Something they bring to you (asking for leave, reporting a delay) is
# left for them to say; something you would ask them about (an interview question, their project, a bug) is asked.
TOPIC_SIDE = (
    "The topic is written from their side. If it is something they would bring to you (asking for leave, telling "
    "you about a delay), open in a way that lets them bring it up rather than doing it for them. If it is something "
    "you would ask them about (an interview question, their project, a bug, their weekend), ask it, in your role."
)


OPENING = (
    "(Start the conversation in character: one or two short sentences that open naturally, the way you'd actually "
    f"start this chat, ending with something they can answer. {TOPIC_SIDE})"
)


PING = (
    "(Some time has passed since you last talked. Ping them out of the blue about this new topic, the way people "
    f"do on a work chat, e.g. a quick 'hey, got a sec?' with the point. One or two short sentences. {TOPIC_SIDE})"
)


async def opening(model: str, person: str, topic: str, targets: list[dict], ping: bool = False) -> list[dict]:
    conv = {"persona": person, "topic": topic, "targets": targets, "messages": []}
    data = await complete_json(
        model,
        dm_messages(conv, PING if ping else OPENING),
        REPLY_SCHEMA,
        "opening",
        temperature=0.8,
        check=check_reply,
        prefer=one_question,
    )
    return [{"speaker": person, **clean_reply(data)}]


NUDGE = (
    "(They haven't answered your last message for a while. Send one short follow-up, the way a real person would "
    "on a chat: a gentle nudge or a small extra detail, in one sentence. Don't repeat your last message.)"
)


async def nudge(model: str, conv: dict, chatter: bool = False) -> list[dict]:
    """Follow-up messages when the learner has gone quiet: in a DM its author nudges them; in a channel the members
    carry on among themselves. chatter is a channel moving on its own, not waiting on the learner."""
    channel = conv.get("channel", "")
    if channel:
        learner = conv.get("learner", "")
        tag = wants_tag(learner, "chatter" if chatter else "idle")
        data = await group_call(model, conv, GROUP_CHATTER if chatter else GROUP_IDLE, "nudge", tag)
        return await ensure_tag(model, channel, clean_group(data, channel, learner), conv["messages"], learner, tag)
    data = await complete_json(
        model,
        dm_messages(conv, NUDGE),
        REPLY_SCHEMA,
        "nudge",
        temperature=0.8,
        max_tokens=300,
        check=check_reply,
        prefer=one_question,
    )
    return [{"speaker": conv["persona"], **clean_reply(data)}]


async def dm_replies(model: str, conv: dict, user_text: str) -> dict:
    """The DM partner's reply to the learner's message."""
    reply = await complete_json(
        model,
        dm_messages(conv, user_text),
        REPLY_SCHEMA,
        "reply",
        temperature=0.8,
        max_tokens=400,
        check=check_reply,
        prefer=one_question,
    )
    return {"replies": [{"speaker": conv["persona"], **clean_reply(reply)}], "reactions": []}


async def channel_replies(model: str, conv: dict, user_text: str) -> dict:
    """The channel's replies to the learner's message, with whoever they tagged answering and members' reactions."""
    channel, learner = conv["channel"], conv.get("learner", "")
    addressed = addressed_members(channel, user_text)
    # When the learner is talking to someone, nobody needs to pull them in.
    tag = not addressed and wants_tag(learner, "turn")
    reply = await group_call(model, conv, user_text, "replies", tag, addressed)
    history = [*conv["messages"], {"role": "user", "content": user_text, "speaker": ""}]
    replies = await ensure_tag(model, channel, clean_group(reply, channel, learner), history, learner, tag)
    replies = await answer_addressed(model, channel, replies, history, learner, addressed)
    return {"replies": replies, "reactions": clean_reactions(reply, channel)}


async def turn(model: str, conv: dict, user_text: str) -> dict:
    finish = channel_replies if conv.get("channel") else dm_replies
    replies = finish(model, conv, user_text)
    if not has_words(user_text):
        # An emoji-only answer is a fine chat reply, with nothing to correct: only the reply is needed.
        return {**skipped_feedback(user_text), **await replies}
    # The replies (with their follow-up calls in a channel) and the correction are independent, so ask for both at
    # once. Two requests that both trigger LM Studio's just-in-time load cancel each other, so go one by one until
    # it is loaded.
    calls = (replies, correction(model, conv, user_text))
    if await is_loaded(model):
        extra, feedback = await asyncio.gather(*calls, return_exceptions=True)
    else:
        extra, feedback = [(await asyncio.gather(call, return_exceptions=True))[0] for call in calls]
    if isinstance(extra, BaseException):
        raise extra
    # Without a reply the turn is lost, but a failed correction should not cost the learner their message.
    if isinstance(feedback, LLMError):
        return {**clean_feedback({}, user_text), "failed": True, **extra}
    if isinstance(feedback, BaseException):
        raise feedback
    return {**clean_feedback(feedback, user_text), **extra}

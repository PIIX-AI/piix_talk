"""Group channels: several members writing in one turn, reacting, tagging the learner and answering when tagged."""

import asyncio
import random
import re

from ..cast import CHANNELS, PEOPLE, REGISTERS, speaker_name, transcript
from ..text import tags
from .lmstudio import LLMError, complete_json
from .replies import REPLY_SCHEMA, asks_too_much, check_reply, clean_reply, keep_questions
from .rules import HISTORY_LIMIT, NATIVE_STYLE_RULE, practice_line, vi_rule

REACTIONS = ["👍", "😂", "❤️", "🔥", "👀", "🙌", "😅", "💯"]


def group_schema(channel: str) -> dict:
    members = CHANNELS[channel]["members"]
    return {
        "type": "object",
        "properties": {
            "reactions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "speaker": {"type": "string", "enum": members},
                        "emoji": {"type": "string", "enum": REACTIONS},
                    },
                    "required": ["speaker", "emoji"],
                },
            },
            "replies": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "speaker": {"type": "string", "enum": members},
                        "to": {"type": "string", "enum": [*members, "learner", "everyone"]},
                        "reply": {"type": "string"},
                        "reply_vi": {"type": "string"},
                    },
                    "required": ["speaker", "to", "reply", "reply_vi"],
                },
            },
        },
        "required": ["reactions", "replies"],
    }


# How often the members tag the learner: a small model told to do it "now and then" never does, so the server
# decides per call and asks for it outright.
TAG_CHANCE = {"opening": 0.5, "chatter": 0.5, "idle": 0.8, "turn": 0.2}


def wants_tag(learner: str, moment: str) -> bool:
    return bool(learner) and random.random() < TAG_CHANCE[moment]


async def member_message(model: str, channel: str, speaker: str, history: list[dict], learner: str, task: str):
    """One message from one member, as a call of its own: writing for the whole group, a small model drops what
    was asked of a particular person."""
    c = CHANNELS[channel]
    messages = [
        {
            "role": "system",
            "content": f"You are {PEOPLE[speaker]['persona']} ({PEOPLE[speaker]['manner']}), chatting in "
            f"#{c['name']}, {c['about']}. How you write: {REGISTERS[c['register']]}. Never act like an assistant or "
            f'a tutor. Return JSON: "reply" is your message; "reply_vi" is it in {vi_rule(c["register"])}.',
        },
        {"role": "user", "content": f"The chat so far:\n{transcript(history, learner, 8)}\n\n({task})"},
    ]
    data = await complete_json(
        model, messages, REPLY_SCHEMA, "member", temperature=0.8, max_tokens=250, check=check_reply
    )
    return {"speaker": speaker, **clean_reply(data)}


async def tag_message(model: str, channel: str, history: list[dict], learner: str) -> dict:
    """One member pulls the learner in by tagging them."""
    task = (
        f"Write your next message: one short sentence that tags @{learner} and asks them something about this, the "
        f"way a teammate pulls someone into the chat. Start with @{learner}."
    )
    r = await member_message(model, channel, random.choice(CHANNELS[channel]["members"]), history, learner, task)
    if not tags(r["reply"], learner):
        r["reply"] = f"@{learner} {r['reply']}"
    return r


def addressed_members(channel: str, text: str) -> list[str]:
    """People the learner tagged (@Alex) or spoke to by name at the start ("Alex, ..."). Like in a team chat, they
    can tag someone outside the channel too, who then joins in."""
    found = []
    for key in PEOPLE:
        name = re.escape(PEOPLE[key]["name"])
        if re.search(rf"@{name}\b", text, re.I) or re.match(rf"\s*(hey\s+|hi\s+)?{name}\b\s*[,:!?]", text, re.I):
            found.append(key)
    return found


async def answer_addressed(model: str, channel: str, replies: list[dict], history: list[dict], learner: str, addressed):
    """Whoever the learner tagged answers first; one the group left out answers in a message of their own."""
    present = {r["speaker"] for r in replies}
    task = (
        f"{learner or 'The learner'} tagged you in their last message. Answer them directly in one or two short "
        "sentences, the way a teammate replies when tagged."
    )
    answers = await asyncio.gather(
        *(member_message(model, channel, key, history, learner, task) for key in addressed if key not in present),
        return_exceptions=True,
    )
    extra = [a for a in answers if not isinstance(a, BaseException)]
    tagged = [r for r in replies if r["speaker"] in addressed]
    return extra + tagged + [r for r in replies if r["speaker"] not in addressed]


async def ensure_tag(model: str, channel: str, replies: list[dict], history: list[dict], learner: str, tag: bool):
    """Add a message tagging the learner when one was wanted and the group did not write it."""
    if not tag or any(tags(r["reply"], learner) for r in replies):
        return replies
    # Someone already speaks to the learner by name: make that the tag rather than adding a message.
    for r in replies:
        named, n = re.subn(rf"(?<!@)\b{re.escape(learner)}\b", f"@{learner}", r["reply"], count=1, flags=re.I)
        if n:
            r["reply"] = named
            return replies
    said = [{"role": "assistant", "content": r["reply"], "speaker": r["speaker"]} for r in replies]
    try:
        return [*replies, await tag_message(model, channel, history + said, learner)]
    except LLMError:
        return replies


def group_prompt(
    channel: str, topic: str, learner: str = "", tag: bool = False, addressed=(), targets: list[dict] = ()
) -> str:
    c = CHANNELS[channel]
    # Only members can be written by the group call; someone tagged from outside answers in a call of their own.
    addressed = [k for k in addressed if k in c["members"]]
    to = " and ".join(PEOPLE[k]["name"] for k in addressed)
    answer = (
        f"The learner's message is addressed to {to}: they reply first, answering the learner directly; others may "
        "chime in after."
        if addressed
        else ""
    )
    tag_rule = (
        f"- Members can tag the learner as @{learner} to pull them in, the way people do in team chats, mostly "
        "when they want the learner's view or answer. At most one tag per turn, and not every turn."
        if learner
        else ""
    )
    members = "\n".join(f"- {key}: {PEOPLE[key]['persona']}; manner: {PEOPLE[key]['manner']}" for key in c["members"])
    names = ", ".join(PEOPLE[key]["name"] for key in c["members"])
    practice = practice_line(targets)
    return f"""You write the next messages in #{c["name"]}, {c["about"]}. What's being talked about: {topic}.{practice}
The members (speaker ids first):
{members}
The learner, a Vietnamese member of the channel who is practising English, also writes here. Every member is a
real person: never act like an assistant, a tutor or an AI, and never mention their English.

How people write here: {REGISTERS[c["register"]]}.

Make it feel like a real, lively group chat, not a panel answering questions:
- Write two to four messages. Usually two or three different members; someone may send two quick messages in
  a row.
- The members talk to each other too, by name ({names}): agree, push back, tease, joke, add a detail or a
  quick story, go off on a small tangent. Not every message is for the learner.
- Mix lengths: some messages are one short sentence, some are just a reaction like "lol", "same", "+1",
  "wait, really?". At most one emoji per message, and not in every message.
- Each member speaks as themselves ("I", "me"), never about themselves by name ("Morgan here" is wrong), and
  keeps their personality.
- Members call the learner "you" (or by name) when talking to them, never "the learner" or "learner": that word
  only describes them in these instructions.
- Pull the learner in now and then with a direct question: at most one question to them in the whole turn,
  from one member only, and at most one question in any message.
- Use what the learner just told you: react to it, never ask them something they have just said.
- Each member reacts to what is being talked about right now, and never repeats a joke or a gripe made earlier
  in the thread.
{tag_rule}
{NATIVE_STYLE_RULE}
- The learner may mix in Vietnamese: understand it and answer in English only.

{answer}
{f"This time, one member tags @{learner} in their message with a question or a request for them." if tag else ""}

Return JSON:
- "reactions": zero to two emoji reactions members put on the learner's latest message (a speaker and an emoji),
  only when it fits, like people do in chat apps.
- "replies": the messages in order; each has "speaker" (a member id), "to" (who it is for: a member id,
  "learner", or "everyone"), "reply" and "reply_vi", the message in {vi_rule(c["register"])}."""


def group_history(messages: list[dict]) -> list[dict]:
    # The model writes for several people, so earlier replies say who wrote them.
    return [
        {
            "role": m["role"],
            "content": f"{speaker_name(m)}: {m['content']}" if m["role"] == "assistant" else m["content"],
        }
        for m in messages[-HISTORY_LIMIT:]
    ]


async def group_call(model: str, conv: dict, instruction: str, name: str, tag: bool, addressed=()) -> dict:
    """Ask for the channel's next messages: its prompt, the chat so far, then the instruction."""
    channel = conv["channel"]
    messages = [
        {
            "role": "system",
            "content": group_prompt(
                channel, conv["topic"], conv.get("learner", ""), tag, addressed, conv.get("targets", [])
            ),
        },
        *group_history(conv["messages"]),
        {"role": "user", "content": instruction},
    ]
    return await complete_json(
        model,
        messages,
        group_schema(channel),
        name,
        temperature=0.9,
        max_tokens=700,
        check=check_group,
        prefer=group_wishes,
    )


def group_wishes(data: dict) -> None:
    """Soft rules for a group turn: more than one voice, one question per message, and one question to the learner
    in the whole turn: two members both asking reads like an interview, not a chat."""
    check_group_size(data)
    if asks_too_much([r for r in data.get("replies") or [] if isinstance(r, dict)]):
        raise LLMError("Hỏi nhiều câu một lượt", retryable=True)


def check_group(data: dict) -> None:
    for r in data.get("replies") or []:
        if isinstance(r, dict):
            check_reply(r)


def check_group_size(data: dict) -> None:
    # A single speaker reads like a DM, not a group chat.
    if len({r.get("speaker") for r in data.get("replies") or [] if isinstance(r, dict)}) < 2:
        raise LLMError("Nhóm trả lời quá ít", retryable=True)


def tidy_member_text(text: str, name: str, learner: str) -> str:
    """The model sometimes starts a message with the speaker's name, copying the history format, marks emphasis
    with markdown, or calls the learner by the prompt's word for them."""
    text = re.sub(rf"^{name}:\s*", "", str(text).strip())
    text = re.sub(r",\s*(?:the\s+)?learner\b", "", re.sub(r"[*`]", "", text)).strip()
    return re.sub(rf"@{re.escape(learner)}\b", f"@{learner}", text, flags=re.I) if learner else text


def clean_group(data: dict, channel: str, learner: str = "") -> list[dict]:
    members = CHANNELS[channel]["members"]
    replies = []
    for r in data.get("replies") or []:
        if not isinstance(r, dict) or r.get("speaker") not in members:
            continue
        reply = tidy_member_text(r.get("reply", ""), PEOPLE[r["speaker"]]["name"], learner)
        if reply:
            replies.append({**r, "reply": reply})
    kept = [{"speaker": r["speaker"], "reply": r["reply"], "reply_vi": r["reply_vi"]} for r in keep_questions(replies)]
    if not kept:
        raise LLMError("Model không trả lời, thử gửi lại", retryable=True)
    return kept[:4]


def clean_reactions(data: dict, channel: str) -> list[dict]:
    members = CHANNELS[channel]["members"]
    seen, out = set(), []
    for r in data.get("reactions") or []:
        if isinstance(r, dict) and r.get("speaker") in members and r.get("emoji") in REACTIONS:
            if (r["speaker"], r["emoji"]) not in seen:
                seen.add((r["speaker"], r["emoji"]))
                out.append({"speaker": r["speaker"], "emoji": r["emoji"]})
    return out[:3]


GROUP_OPENING = (
    "(Start a new discussion about the topic: one member posts, and one or two others jump in, reacting to each "
    "other. End with something that pulls the learner in, like a question to them. No reactions yet.)"
)


GROUP_CHATTER = (
    "(Some time has passed. The channel picks up again on its own, the way a real team chat does: one to three "
    "messages where members carry on with the topic or a related thing, talking to each other. The learner may "
    "not be around; a question to them is fine but not needed. Don't repeat earlier messages. No reactions.)"
)


GROUP_IDLE = (
    "(The learner hasn't written for a while. Keep the channel going like a real group chat: one to three "
    "messages where members carry on with the topic among themselves, and maybe one of them asks the learner "
    "directly. Don't repeat earlier messages. No reactions.)"
)


async def group_opening(model: str, channel: str, topic: str, learner: str, targets: list[dict]) -> list[dict]:
    tag = wants_tag(learner, "opening")
    conv = {"channel": channel, "topic": topic, "learner": learner, "targets": targets, "messages": []}
    data = await group_call(model, conv, GROUP_OPENING, "opening", tag)
    return await ensure_tag(model, channel, clean_group(data, channel, learner), [], learner, tag)

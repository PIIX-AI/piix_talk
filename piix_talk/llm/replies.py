"""Replies in a direct message: the prompt that makes the other person write like a coworker, and the checks that
reject a reply that is cut off, in Vietnamese, or asks too many questions."""

import itertools

from ..cast import PEOPLE, REGISTERS
from ..text import cut_off, looks_vietnamese, normalize, sentences
from .lmstudio import LLMError
from .rules import NATIVE_STYLE_RULE, history_messages, practice_line, vi_rule

REPLY_SCHEMA = {
    "type": "object",
    "properties": {"reply": {"type": "string"}, "reply_vi": {"type": "string"}},
    "required": ["reply", "reply_vi"],
}


def reply_prompt(person: str, topic: str, targets: list[dict] = ()) -> str:
    topic_line = f"What you're talking about: {topic}." if topic else "Pick a realistic thing to talk about."
    p = PEOPLE[person]
    return f"""You are {p["persona"]}. Your manner: {p["manner"]}. {topic_line}{practice_line(targets)}
You're messaging each other on a chat app, so write like a chat message.
You're chatting with a Vietnamese person who is practising English. Stay in character as a real person:
never act like an assistant, a tutor or an AI.

How you talk: {REGISTERS[p["register"]]}.

Rules:
- Keep it short: 1-3 sentences, usually under 35 words.
- Answer what they asked or requested first (a manager approves, refuses or names a condition), and use what
  they already told you instead of asking it again. Then add something of your own like a real person would:
  an opinion, a quick story, a detail, a suggestion, a mild disagreement.
- Ask at most one question, and only when it moves the chat forward. Not every turn needs a question.
{NATIVE_STYLE_RULE}
- Never correct their English or mention learning. They may mix in Vietnamese: understand it and answer
  in English only.

Return JSON: "reply" is what you say; "reply_vi" is your reply in {vi_rule(p["register"])}.

Tone examples (not about this chat):
They: "My cat is sick so I not sleep well last night"
Bad: "Oh no, that sounds really stressful! I hope your cat feels better soon. What's wrong with it?"
Good (casual): "Aw, poor thing. Mine had a stomach bug last year and I was up every hour. Is she eating?"
They: "The client want to add 2 more feature before the release"
Bad: "I understand that scope changes can be challenging. Could you elaborate on the features?"
Good (professional): "Two more this late? Let's see what they are first. If they're big, we'll need to
move the date or drop something."
"""


def check_reply(data: dict) -> None:
    reply = str(data.get("reply", ""))
    if looks_vietnamese(reply):
        raise LLMError("Model trả lời bằng tiếng Việt, thử gửi lại", retryable=True)
    if cut_off(reply.strip()):
        raise LLMError("Model trả lời bị cụt, thử gửi lại", retryable=True)


# A real person asks one thing at a time: one question per message, and in a group one question to the learner per
# turn (two members both asking reads like an interview, not a chat). The prompts ask for it; asks_too_much makes a
# call try once more when the model did not listen; keep_questions holds the line on what is left.


def asks_learner(message: dict) -> bool:
    """A group message with a question for the learner, by who the model says it is for."""
    return message.get("to") == "learner" and "?" in str(message.get("reply", ""))


def asks_too_much(messages: list[dict]) -> bool:
    return any(str(m.get("reply", "")).count("?") > 1 for m in messages) or sum(map(asks_learner, messages)) > 1


def one_question(data: dict) -> None:
    if asks_too_much([data]):
        raise LLMError("Hỏi nhiều câu một lúc", retryable=True)


def first_question(text: str) -> str:
    """The text up to the end of its first question when more follows it ("How was it? Did you go?")."""
    i = text.find("?")
    return text[: i + 1] if 0 <= i < len(text) - 1 and "?" in text[i + 1 :] else text


def before_question(text: str) -> str:
    """The sentences before the text's question."""
    return " ".join(itertools.takewhile(not_question, sentences(text)))


def not_question(sentence: str) -> bool:
    return "?" not in sentence


def keep_questions(messages: list[dict]) -> list[dict]:
    """The messages with one question each at most, and one question to the learner in all: a later one goes, and a
    message that was only that question with it. The Vietnamese is cut the same way as the English."""
    out, asked = [], False
    for m in messages:
        reply, vi = str(m.get("reply", "")).strip(), str(m.get("reply_vi", "")).strip()
        cut = first_question(reply)
        if cut != reply:
            reply, vi = cut, first_question(vi)
        if asks_learner({**m, "reply": reply}):
            if asked:
                reply, vi = before_question(reply), before_question(vi)
            asked = True
        if reply:
            out.append({**m, "reply": reply, "reply_vi": vi})
    return out


def opener(text: str) -> str:
    """The word a message starts with."""
    words = normalize(text).split()
    return words[0] if words else ""


def dm_messages(conv: dict, instruction: str) -> list[dict]:
    # The same first word every time ("Oh,", "Ugh,") makes a person sound like a template: they are told which ones
    # their last messages started with.
    used = list(dict.fromkeys(opener(m["content"]) for m in conv["messages"][-6:] if m["role"] == "assistant"))
    avoid = (
        f"\nYour last messages started with: {', '.join(w for w in used if w)}. Start this one differently."
        if any(used)
        else ""
    )
    return [
        {"role": "system", "content": reply_prompt(conv["persona"], conv["topic"], conv.get("targets", [])) + avoid},
        *history_messages(conv["messages"]),
        {"role": "user", "content": instruction},
    ]


def clean_reply(data: dict) -> dict:
    kept = keep_questions([data])
    if not kept:
        raise LLMError("Model không trả lời, thử gửi lại")
    return {"reply": kept[0]["reply"], "reply_vi": kept[0]["reply_vi"]}

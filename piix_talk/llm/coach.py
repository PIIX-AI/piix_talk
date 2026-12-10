"""Help while chatting: hints for fixing a mistake without giving the answer away, and reply suggestions."""

import asyncio
import json
import re

from ..cast import CHANNELS, PEOPLE, REGISTERS, transcript
from ..text import looks_vietnamese, normalize, without_fix
from .correction import proofread
from .lmstudio import LLMError, complete_json
from .patterns import build_skeleton
from .rules import BLANKS_RULE, BLANKS_SCHEMA, VI_TRANSLATION_RULE, vi_rule

GUIDE_SCHEMA = {
    "type": "object",
    "properties": {
        "understood_vi": {"type": "string"},
        "effect_vi": {"type": "string"},
        "intent_vi": {"type": "string"},
        "blanks": BLANKS_SCHEMA,
    },
    "required": ["understood_vi", "effect_vi", "intent_vi", "blanks"],
    "additionalProperties": False,
}


# Worked examples of different kinds of mistake, each read on its own terms: with a single example the model copied
# its note about tense onto mistakes that have nothing to do with time.
GUIDE_EXAMPLES = [
    (
        "Last week I meet the client ở Đà Nẵng",
        "I meet",
        "I met",
        "Last week I met the client in Da Nang.",
        {
            "understood_vi": "Tuần trước mình gặp khách hàng ở Đà Nẵng",
            "effect_vi": "nghe như việc hay làm, lệch với 'tuần trước'",
            "intent_vi": "Tuần trước mình gặp khách hàng ở Đà Nẵng.",
            "blanks": [
                {"words": "Last week", "class": "thời gian"},
                {"words": "client", "class": "danh từ"},
                {"words": "Da Nang", "class": "tên riêng"},
            ],
        },
    ),
    (
        "nếu được thì we can to deploy vào tối nay",
        "can to deploy",
        "can deploy",
        "If possible, we can deploy tonight.",
        {
            "understood_vi": "nếu được thì chúng ta có thể để deploy vào tối nay",
            "effect_vi": "",
            "intent_vi": "Nếu được thì tối nay mình deploy luôn nhé.",
            "blanks": [{"words": "possible", "class": "tính từ"}, {"words": "tonight", "class": "thời gian"}],
        },
    ),
    (
        "My manager often ask me for updates",
        "often ask",
        "often asks",
        "My manager often asks me for updates.",
        {
            "understood_vi": "Quản lý của mình hay hỏi mình cập nhật tiến độ",
            "effect_vi": "",
            "intent_vi": "Quản lý hay hỏi mình cập nhật tiến độ.",
            "blanks": [{"words": "manager", "class": "danh từ"}, {"words": "updates", "class": "danh từ"}],
        },
    ),
    (
        "Doctor said I should stop to drink coffee",
        "stop to drink",
        "stop drinking",
        "The doctor said I should stop drinking coffee.",
        {
            "understood_vi": "Bác sĩ nói mình nên dừng lại để uống cà phê",
            "effect_vi": "nghe như bác sĩ bảo bạn dừng việc đang làm để đi uống cà phê, chứ không phải bỏ cà phê",
            "intent_vi": "Bác sĩ bảo mình nên bỏ cà phê.",
            "blanks": [{"words": "doctor", "class": "danh từ"}, {"words": "coffee", "class": "danh từ"}],
        },
    ),
]


def guide_input(message: str, wrong: str, right: str, corrected: str) -> str:
    return f"Message: {message}\nWrong: {wrong}\nFix: {right}\nCorrected: {corrected}"


GUIDE_PROMPT = f"""You help a Vietnamese learner fix a mistake in a chat message they just sent. You get their message
(it may mix Vietnamese and English), the wrong part with its fix, and the corrected sentence, which is all English.
Return JSON:
- understood_vi: how a native English speaker would read their message exactly as written, as plain Vietnamese: word
  for word with its mistakes, no notes or brackets. Their Vietnamese parts stay as they are.
- effect_vi: only when the mistake changes what the reader understands (the wrong time, another meaning, unclear
  who does what), one short Vietnamese clause on what the reader thinks they meant ("nghe như..."). Never the
  grammar rule, and never the fixed words: the learner is about to find the fix themselves. Empty when the
  meaning still comes across and the mistake only makes it sound wrong, which is the usual case for agreement,
  plurals, articles and verb forms.
- intent_vi: the corrected sentence in {VI_TRANSLATION_RULE}.
- blanks: words of the corrected sentence (never of the message) to hide in a structure hint: {BLANKS_RULE}. The
  fix itself is the part to practise.

Examples:

""" + "\n\n".join(
    f"{guide_input(*case[:4])}\nJSON: {json.dumps(case[4], ensure_ascii=False)}" for case in GUIDE_EXAMPLES
)


def check_guide(data: dict) -> None:
    if not str(data.get("intent_vi", "")).strip():
        raise LLMError("Model viết hướng dẫn bị lỗi", retryable=True)


async def mistake_guide(model: str, message: str, wrong: str, right: str, corrected: str) -> dict:
    """What helps the learner fix their own mistake: how their message comes across (and, when the mistake changes
    it, how), what it should say, and the structure of the corrected sentence."""
    content = guide_input(message, wrong, right, corrected)
    messages = [{"role": "system", "content": GUIDE_PROMPT}, {"role": "user", "content": content}]

    data = await complete_json(model, messages, GUIDE_SCHEMA, "guide", max_tokens=450, check=check_guide)
    effect = str(data.get("effect_vi", "")).strip()
    return {
        # A note in brackets is the effect's job; one left in the reading would say it twice.
        "understood_vi": re.sub(r"\s*\([^)]*\)\s*$", "", str(data.get("understood_vi", "")).strip()),
        # The effect says how the reader takes the message; one naming the fix only gives it away.
        "effect_vi": "" if without_fix(effect, wrong, right) != effect else effect,
        "intent_vi": str(data["intent_vi"]).strip(),
        # The structure hint is a bonus: without blanks that fit the sentence it is left out, never the whole guide.
        "skeleton": build_skeleton(corrected, data.get("blanks"), right),
    }


SUGGEST_SCHEMA = {
    "type": "object",
    "properties": {
        "suggestions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "style": {"type": "string", "enum": ["short", "detail", "ask"]},
                    "en": {"type": "string"},
                    "vi": {"type": "string"},
                },
                "required": ["style", "en", "vi"],
            },
        }
    },
    "required": ["suggestions"],
}


def check_suggestions(data: dict) -> None:
    items = [x for x in data.get("suggestions") or [] if isinstance(x, dict)]
    if not items or any(looks_vietnamese(str(x.get("en", ""))) for x in items):
        raise LLMError("Model gợi ý bị lỗi", retryable=True)


async def suggest_replies(model: str, conv: dict, learner: str = "") -> list[dict]:
    """Three replies the learner could send next, for when they do not know what to say."""
    channel = conv.get("channel", "")
    who = (
        f"#{CHANNELS[channel]['name']}, {CHANNELS[channel]['about']}"
        if channel
        else f"a chat with {PEOPLE[conv['persona']]['persona']}"
    )
    you = learner or "Learner"
    messages = [
        {
            "role": "system",
            "content": f"""You help a Vietnamese learner of English reply in {who}. They are "{you}" in the chat.
How people write here: {REGISTERS[conv["register"]]}.
Suggest three replies they could send next, answering what was last said to them (a question or a tag first):
- "short": a short, simple answer.
- "detail": an answer with one detail or reason.
- "ask": an answer that also asks something back to keep the chat going.
Each is natural spoken English a native speaker would send in this chat, one or two sentences, easy enough for a
learner. "vi" is its meaning in {vi_rule(conv["register"])}.""",
        },
        {"role": "user", "content": f"The chat so far:\n{transcript(conv['messages'], learner)}"},
    ]
    data = await complete_json(
        model, messages, SUGGEST_SCHEMA, "suggest", temperature=0.7, max_tokens=500, check=check_suggestions
    )
    seen, out = set(), []
    for x in data["suggestions"]:
        en = re.sub(rf"^{re.escape(you)}:\s*", "", str(x.get("en", "")).strip())
        if en and normalize(en) not in seen and x.get("style") in {"short", "detail", "ask"}:
            seen.add(normalize(en))
            out.append({"style": x["style"], "en": en, "vi": str(x.get("vi", "")).strip()})
    out = out[:3]
    # Each one goes through the same correction as the learner's own messages, so a suggestion they send is never
    # then marked wrong ("so local mutex is enough" -> "so a local mutex is enough").
    fixed = await asyncio.gather(*(proofread(model, conv, x["en"]) for x in out))
    return [{**x, "en": en} for x, en in zip(out, fixed, strict=True)]

"""Examples on a review card: the sentence pattern with examples from other situations, and other ways to say it."""

import json
import re
from functools import partial

from ..text import SLOT, looks_vietnamese, normalize, plain
from .cards import PARAPHRASE_PROMPT, right_and_same
from .lmstudio import LLMError, complete_json
from .patterns import PATTERN_SCHEMA, build_skeleton, clean_formula, follows, pattern_examples, too_close
from .rules import BLANKS_RULE, BLANKS_SCHEMA, VI_TRANSLATION_RULE

TONES = ["casual", "neutral", "formal"]


EXAMPLES_SCHEMA = {
    **PATTERN_SCHEMA,
    "properties": {
        **PATTERN_SCHEMA["properties"],
        "text_vi": {"type": "string"},
        "blanks": BLANKS_SCHEMA,
        "paraphrases": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "en": {"type": "string"},
                    "vi": {"type": "string"},
                    "tone": {"type": "string", "enum": TONES},
                },
                "required": ["en", "vi", "tone"],
            },
        },
    },
    "required": [*PATTERN_SCHEMA["required"], "text_vi", "blanks", "paraphrases"],
    # Without it the model sometimes adds keys of its own ("pattern-final"...) until it runs out of tokens.
    "additionalProperties": False,
}


EXAMPLES_PROMPT = f"""You help a Vietnamese learner remember an English sentence or phrase from a flashcard by
showing it at work in other situations. Return JSON:
- text_vi: how a native speaker understands the text itself, in {VI_TRANSLATION_RULE}.
- blanks: the words of the text to hide in a structure hint, so the learner fills them in: {BLANKS_RULE}. Pick
  them from the parts that change in your pattern (N, Time, Place...), never from the words it keeps.
- paraphrases: two other ways a native speaker would say the text itself: one more casual ("casual") and one
  plain and polite, the way you would write to a colleague ("neutral"; never legal or textbook English: not "Kindly
  provide the document at your earliest convenience" but "Could you share the doc once it's ready?"; not
  "I have a preference for tea" but "I'd rather have tea"). Same meaning and the same stance (a dislike stays a
  dislike, a request stays a request), different words, natural correct English with the same grammar the text
  uses for its time (a state that started in the past and goes on takes the present perfect); each with "en",
  "vi" ({VI_TRANSLATION_RULE}, saying exactly what the paraphrase says, not another action) and "tone".
- pattern: the grammar formula of the text, reusable in other situations: keep the structure words and fixed
  expressions (phrasal verbs, set phrases) as words, and write every part that changes as a word-class symbol,
  all joined with " + ". Symbols: S (subject), V (verb), V-ing, to V, V2 (past), V3 (past participle), N (noun),
  O (object), Adj, Adv, Time, Place. Words tied to this situation (names, tools like Kafka, the topic) become
  symbols. "It's just a queue when we use Kafka to pass events" -> "It's just + N + when + S + use +
  N + to + V + O"; "ran out of disk space" -> "run out of + N"; "Can we push the meeting back to Friday?" ->
  "Can + S + push + O + back to + Time?". If a part to practise is given (a fixed mistake), keep that part's
  grammar visible: "I can't believe she did it" -> "I can't believe + S + V2 + O". One plain symbol per
  part: no notes in brackets, no "A/B".
- use_vi: when to use the pattern in general, one short Vietnamese sentence: the kind of situation, never this
  text's own time, place, names or topic (bad: "kể việc bạn làm từ sáng tới giờ"; good: "kể một việc bắt đầu
  từ trước và vẫn đang làm").
- examples: three new short sentences (under 15 words each) that follow the pattern exactly, keeping its words
  and filling its symbols, in different situations: one
  at work, one in daily life, one chatting with friends. Each must sound like something a native speaker
  would really say, correct and natural, with "vi", its meaning in {VI_TRANSLATION_RULE}.

Example text: "Should we try that new spot near Ben Thanh Market?"
JSON: {
    json.dumps(
        {
            "text_vi": "Mình thử cái quán mới gần chợ Bến Thành nha?",
            "blanks": [
                {"words": "new", "class": "tính từ"},
                {"words": "spot", "class": "danh từ"},
                {"words": "Ben Thanh Market", "class": "tên riêng"},
            ],
            "paraphrases": [
                {
                    "en": "Wanna check out that new place near Ben Thanh Market?",
                    "vi": "Đi thử quán mới gần chợ Bến Thành không?",
                    "tone": "casual",
                },
                {
                    "en": "Would you like to try the new restaurant near Ben Thanh Market?",
                    "vi": "Bạn có muốn thử nhà hàng mới gần chợ Bến Thành không?",
                    "tone": "neutral",
                },
            ],
            "pattern": "Should we try + N?",
            "use_vi": "Rủ ai đó cùng thử một thứ mới, nhẹ nhàng như một gợi ý.",
            "examples": [
                {"en": "Should we try a different approach for the API?", "vi": "Mình thử cách khác cho API nhé?"},
                {"en": "Should we try the new ramen place tonight?", "vi": "Tối nay mình thử quán ramen mới nha?"},
                {
                    "en": "Should we try that board game this weekend?",
                    "vi": "Cuối tuần này thử chơi board game đó không?",
                },
            ],
        },
        ensure_ascii=False,
    )
}"""


def check_examples(data: dict) -> None:
    examples = pattern_examples(data)
    if len(examples) < 2 or any(looks_vietnamese(e["en"]) for e in examples):
        raise LLMError("Model viết ví dụ bị lỗi", retryable=True)


def prefer_formula(data: dict, *, text: str) -> None:
    # Ask again only for a pattern that is not a formula (a short phrase may be its own pattern) or that is the
    # text again; examples not following it are just left out below.
    # A pattern in [slots] is the structure hint again: the card would show the same hint twice.
    pattern = clean_formula(str(data.get("pattern", "")))
    if (" + " not in pattern and len(text.split()) >= 4) or SLOT.search(pattern) or too_close(pattern, text):
        raise LLMError("Cấu trúc câu chưa viết theo loại từ", retryable=True)
    # Examples shown under a formula they do not follow teach another structure: ask once more.
    if " + " in pattern and not any(follows(pattern, e["en"]) for e in pattern_examples(data)):
        raise LLMError("Ví dụ không theo cấu trúc", retryable=True)


async def card_examples(model: str, text: str, practise: str = "", keep: str = "") -> dict:
    """A review card's sentence pattern with three examples in other situations, English and Vietnamese, and
    what the card's own sentence means to a native speaker. keep is the fixed part of a mistake, which the
    structure hint must show as it is."""
    content = f"{text}\nPart to practise: {practise}" if practise else text
    messages = [{"role": "system", "content": EXAMPLES_PROMPT}, {"role": "user", "content": content}]
    data = await complete_json(
        model,
        messages,
        EXAMPLES_SCHEMA,
        "examples",
        max_tokens=700,
        check=check_examples,
        prefer=partial(prefer_formula, text=text),
    )
    pattern = clean_formula(re.sub(r"[*`]", "", str(data.get("pattern", ""))).strip())
    skeleton = build_skeleton(text, data.get("blanks"), keep, pattern)
    if SLOT.search(pattern) or normalize(pattern) == normalize(skeleton):
        pattern = ""  # The same hint as the skeleton: shown once.
    examples = [e for e in pattern_examples(data) if not says_toi(e["vi"])]
    # The examples show the formula at work: those that keep its words, when any do.
    following = [e for e in examples if follows(pattern, e["en"])]
    return {
        "pattern": pattern,
        "use_vi": str(data.get("use_vi", "")).strip(),
        "examples": (following or examples)[:3],
        "text_vi": str(data.get("text_vi", "")).strip(),
        "skeleton": skeleton,
        "paraphrases": await correct_only(model, text, paraphrases_of(data, text)),
    }


async def correct_only(model: str, text: str, items: list[dict]) -> list[dict]:
    """The paraphrases that are correct English and say what the text says: they are shown as model English, so one
    with a mistake or another meaning would teach it. If the check fails they are kept, as the text itself is."""
    if not items:
        return items
    good = await right_and_same(model, PARAPHRASE_PROMPT, text, [p["en"] for p in items])
    return items if good is None else [p for p, ok in zip(items, good, strict=True) if ok]


# Stiff, letter-like English that a "plain and polite" paraphrase must not have: nominalised openings ("Please inform
# me", "I have an interest in") and formal words a colleague would not write in a chat ("prior to", "notify").
STIFF = re.compile(
    r"^(please (inform|advise|be advised)|i have an? (interest|need|desire)|i would like to (inform|request)|"
    r"it is (requested|advised))\b|\b(kindly|prior to|notify|at your earliest|in regards? to|commence)\b",
    re.I,
)


def says_toi(vi: str) -> bool:
    """Vietnamese that uses "tôi": the app always says "mình" and "bạn", so it reads stiff and out of place."""
    return bool(re.search(r"(?<!\w)tôi(?!\w)", vi, re.I))


def paraphrases_of(data: dict, text: str) -> list[dict]:
    """Other ways to say the text: English, short, and not the text again."""
    out, seen = [], {plain(text)}
    for p in pattern_examples(data, "paraphrases"):
        en, vi = p["en"], p["vi"]
        tone = p.get("tone") if p.get("tone") in TONES else "neutral"
        if (
            plain(en) not in seen
            and not looks_vietnamese(en)
            and not says_toi(vi)
            and len(en.split()) <= 25
            and not (tone != "casual" and STIFF.search(en))
        ):
            seen.add(plain(en))
            out.append({"en": en, "vi": vi, "tone": tone})
    return out[:2]

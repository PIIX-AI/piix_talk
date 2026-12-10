"""Sentence patterns: a reusable frame with blanks from a sentence, and the word-class skeleton shown as a hint."""

import json
import re

from ..text import SLOT, SMALL_WORDS, TOKEN, find_words, normalize
from .lmstudio import LLMError, complete_json
from .rules import SLOT_LABELS, VI_TRANSLATION_RULE

PATTERN_SCHEMA = {
    "type": "object",
    "properties": {
        "pattern": {"type": "string"},
        "use_vi": {"type": "string"},
        "examples": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"en": {"type": "string"}, "vi": {"type": "string"}},
                "required": ["en", "vi"],
            },
        },
    },
    "required": ["pattern", "use_vi", "examples"],
}


PATTERN_PROMPT = f"""You help a Vietnamese learner of English reuse what they just said. From the English sentence,
take ONE sentence pattern they can reuse in other situations: keep the useful structure words and replace the
parts that belong to this situation with short English slots in square brackets, like [time], [reason],
[someone], [do something], [place]. Pick the most reusable frame in the sentence (asking for something, giving a
reason, suggesting, a phrasal verb with its object...), not the whole sentence word for word. Keep phrasal verbs
and fixed expressions as words, the part worth learning (push [something] back, not [verb] [something]). If the
sentence has two ideas, use only the more useful one.

Return JSON:
- pattern: the frame with one to three [slots].
- use_vi: when to use it, one short sentence in Vietnamese.
- examples: two new sentences that use the pattern in different situations (one at work, one in daily life),
  each with "vi", its meaning in {VI_TRANSLATION_RULE}.
If the sentence is too short to have a useful pattern (like "ok" or "thanks"), return an empty pattern and no
examples.

Example sentence: "Hi Morgan, I'd like to take next Friday off because of my sister's wedding."
JSON: {
    json.dumps(
        {
            "pattern": "I'd like to take [time] off because of [reason].",
            "use_vi": "Xin nghỉ một khoảng thời gian và nói lý do, lịch sự vừa phải.",
            "examples": [
                {
                    "en": "I'd like to take Monday morning off because of a doctor's appointment.",
                    "vi": "Mình muốn xin nghỉ sáng thứ Hai vì có lịch khám bác sĩ.",
                },
                {
                    "en": "I'd like to take the weekend off because of my exams.",
                    "vi": "Mình muốn nghỉ cuối tuần này vì phải thi.",
                },
            ],
        },
        ensure_ascii=False,
    )
}"""


def check_pattern(data: dict) -> None:
    if len(str(data.get("pattern", ""))) > 200:
        raise LLMError("Model tìm cấu trúc câu bị lỗi", retryable=True)
    # More slots than words worth learning is a skeleton, not a pattern.
    if str(data.get("pattern", "")).count("[") > 3:
        raise LLMError("Cấu trúc câu quá chung chung", retryable=True)


async def sentence_pattern(model: str, sentence: str) -> dict:
    """A reusable frame from a sentence, or {"pattern": ""} when there is nothing worth reusing."""
    messages = [{"role": "system", "content": PATTERN_PROMPT}, {"role": "user", "content": sentence}]
    data = await complete_json(model, messages, PATTERN_SCHEMA, "pattern", max_tokens=500, check=check_pattern)
    result = pattern_result(data, 2)
    # A pattern without a slot is just the sentence again.
    if "[" not in result["pattern"] or not result["examples"]:
        return {"pattern": ""}
    return result


def pattern_examples(data: dict, key: str = "examples") -> list[dict]:
    """The {en, vi} items of a list in a model's answer, both filled (other fields kept)."""
    items = (
        {**e, "en": str(e.get("en", "")).strip(), "vi": str(e.get("vi", "")).strip()}
        for e in data.get(key) or []
        if isinstance(e, dict)
    )
    return [e for e in items if e["en"] and e["vi"]]


def pattern_result(data: dict, count: int) -> dict:
    """A PATTERN_SCHEMA answer, cleaned: the frame without markdown, when to use it, and its examples."""
    pattern = re.sub(r"[*`]", "", str(data.get("pattern", ""))).strip()
    return {
        "pattern": pattern,
        "use_vi": str(data.get("use_vi", "")).strip(),
        "examples": pattern_examples(data)[:count],
    }


# Word-class symbols in a grammar formula ("S + V + O"), as the model writes them.
FORMULA_SYMBOLS = {"s", "v", "v-ing", "to v", "v2", "v3", "n", "o", "adj", "adv", "time", "place"}


def formula_parts(pattern: str) -> list[str]:
    return [p.strip() for p in pattern.split("+") if p.strip()]


def is_symbol(part: str) -> bool:
    """A formula part made of symbols ("N", "Time/N", "V (condition)"), read as the page reads it."""
    keys = re.sub(r"\(.*?\)", "", part).strip(" .?!,").split("/")
    return all(k.strip().lower() in FORMULA_SYMBOLS for k in keys)


def formula_words(pattern: str) -> list[str]:
    """The words a formula (or a [slot] pattern) keeps as they are."""
    return normalize(" ".join(p for p in formula_parts(SLOT.sub(" ", pattern)) if not is_symbol(p))).split()


def clean_formula(pattern: str) -> str:
    """A grammar formula as the page expects it: plain symbols (N, not N1 or "(Time)"), no empty parts."""
    if "+" not in pattern or SLOT.search(pattern):
        return pattern
    parts = []
    for part in formula_parts(pattern):
        part = re.sub(r"^\((.*)\)([.?!,]?)$", r"\1\2", part)
        part = re.sub(r"\b(S|N|O|Adj|Adv)\d\b", r"\1", part)  # N1, N2 -> N (V2 and V3 are their own symbols)
        parts.append(part)
    return " + ".join(parts)


def follows(pattern: str, sentence: str) -> bool:
    """A sentence that keeps most of the formula's words, in order (its symbols filled with anything; a verb in
    the formula may change form, ran for run)."""
    kept = formula_words(pattern)
    words, at, found = normalize(sentence).split(), 0, 0
    for word in kept:
        if word in words[at:]:
            at = words.index(word, at) + 1
            found += 1
    return found >= len(kept) * 2 / 3


def too_close(pattern: str, text: str) -> bool:
    """A pattern that is the text with a few words swapped: it keeps most of a longer text's words. (A short
    phrase is its own pattern, so it is never too close.)"""
    words = normalize(text).split()
    return len(words) >= 6 and len(formula_words(pattern)) >= 0.6 * len(words)


def norm_token(token: str) -> str:
    """A token as build_skeleton compares it: lowercase, with plain apostrophes."""
    return token.lower().replace("’", "'")


def word_list(part: str) -> list[str]:
    """The words of a part, as build_skeleton matches them."""
    return [norm_token(t) for t in TOKEN.findall(part) if re.match(r"[\w']", t)]


def build_skeleton(text: str, blanks: list, keep: str = "", pattern: str = "") -> str:
    """A structure hint for the text: its own words, with those the model picked replaced by their word class
    ("Should we try that [tính từ] [danh từ] near [tên riêng]?"). keep (the fixed part of a mistake) is never
    blanked: a slot over it would hide the very thing to practise. Nor are the words the sentence's grammar formula
    (pattern) keeps as they are: those make the expression ("pick + O + up" keeps "pick"). "" when there is nothing
    to hint: a short phrase is its own structure. At most four slots, never over structure words alone (a hint of
    only slots and "the" teaches nothing)."""
    if len(text.split()) <= 4:
        return ""
    tokens = TOKEN.findall(text)
    norm = [norm_token(t) for t in tokens]
    words = [i for i, t in enumerate(tokens) if re.match(r"[\w']", t)]
    kept = find_words(norm, words, word_list(keep), set()) if keep else set()
    fixed = set(formula_words(pattern)) if " + " in pattern else set()
    slots: dict[int, str] = {}
    taken = set(kept)
    for blank in blanks if isinstance(blanks, list) else []:
        if not isinstance(blank, dict) or blank.get("class") not in SLOT_LABELS:
            continue
        want = word_list(str(blank.get("words", "")))
        span = find_words(norm, words, want, taken)
        if (
            not span
            or len(slots) == 4
            or all(w in SMALL_WORDS for w in want)
            # A number is one word ("two", "3"); "a lot of" is no number.
            or (blank["class"] == "số" and len(want) > 1)
            or fixed & set(want)
        ):
            continue
        slots[min(span)] = blank["class"]
        taken |= span
    covered = taken - kept
    if not slots or all(i in covered or norm[i] in SMALL_WORDS for i in words):
        return ""
    out: list[str] = []
    for i, t in enumerate(tokens):
        if i not in covered:
            out.append(t)
        elif i in slots and not (out and out[-1] == f"[{slots[i]}]" and i - 1 in covered):
            # Words of one name or phrase side by side ("Ben Thanh Market") are one slot.
            out.append(f"[{slots[i]}]")
    return re.sub(r" (?=[.,!?;:%)])|(?<=\() ", "", " ".join(out))

"""Review cards: preparing a mistake card, vetting a saved phrase, checking other accepted answers, and sorting old
mistakes into categories."""

import json
from functools import partial

from ..text import (
    SLOT,
    chat_lines,
    contains,
    english_part,
    english_with,
    expression,
    looks_vietnamese,
    plain,
    real_fix,
    related,
    replace_first,
    sentence_with,
    similar,
    spelling_hint,
)
from .lmstudio import LLMError, complete_json
from .rules import GRAMMAR_CATEGORIES, GRAMMAR_GUIDE, VI_TRANSLATION_RULE
from .translation import translate

VET_SCHEMA = {
    "type": "object",
    "properties": {"keep": {"type": "boolean"}, "en": {"type": "string"}, "vi": {"type": "string"}},
    "required": ["keep", "en", "vi"],
}


VET_MAX_WORDS = 12


VET_PROMPT = f"""You check a flashcard before a Vietnamese learner of English reviews it. You get the chat where it
came up (it may be missing) and the card: English and its Vietnamese meaning (which may be empty). The English
may come from a wrong correction, from the learner's own words, or be a whole long message. Return JSON:
- keep: false only if it is not worth a card: a name or @tag alone, one everyday word any learner knows (guys,
  ok, thanks), or garbled text. Otherwise true, also when it has a grammar mistake: then `en` fixes it.
- en: the shortest piece worth learning, said right: correct grammar, the meaning the speaker had in this chat,
  and the chat's tone (casual stays casual). Cut what is not part of the expression: names, @tags, greetings,
  filler words and extra sentences. One phrase or one short sentence, at most {VET_MAX_WORDS} words. `en` is
  always a fixed or trimmed piece of the card's own English, never other words taken from the chat: the chat only
  tells you the meaning and tone. If it is already right and short, return it unchanged.
- vi: {VI_TRANSLATION_RULE}, for exactly `en` as it is used in this chat.

Examples:

Chat: Jordan: How was the 1:1?
Card: en "a meeting that talked about my salary" | vi "một buổi họp nói về lương của tôi"
JSON: {{"keep": true, "en": "a meeting about my salary", "vi": "một buổi họp về lương của tôi"}}

Chat: Morgan: Let's lock the scope first.
Card: en "@Linh quick question on the validation plan – do you think your unit test coverage is enough for core
validation this week?" | vi "Linh ơi hỏi nhanh, bạn nghĩ unit test coverage đủ cho tuần này không?"
JSON: {{"keep": true, "en": "Do you think your test coverage is enough?", "vi": "Bạn nghĩ test coverage của
bạn đã đủ chưa?"}}

Chat: Priya: Can we move the demo to Thursday?
Card: en "push back the deadline" | vi "lùi deadline"
JSON: {{"keep": true, "en": "push back the deadline", "vi": "lùi deadline"}}

Chat: Alex: Should we use Redis or just keep it in memory?
Card: en "it's worth to try" | vi "đáng thử"
JSON: {{"keep": true, "en": "it's worth a try", "vi": "đáng để thử"}}

Chat: Alex: Lunch?
Card: en "guys" | vi "mọi người"
JSON: {{"keep": false, "en": "guys", "vi": "mọi người"}}"""


def check_vet(data: dict, *, en: str) -> None:
    if data.get("keep") and (
        not str(data.get("vi", "")).strip()
        or looks_vietnamese(str(data.get("en", "")))
        or len(str(data.get("en", "")).split()) > max(15, len(en.split()) + 3)
    ):
        raise LLMError("Model kiểm tra cụm từ bị lỗi", retryable=True)


def prefer_short_phrase(data: dict) -> None:
    # A whole message saved with + Ôn is too long to recall: one more try for the expression inside it.
    if data.get("keep") and len(str(data.get("en", "")).split()) > VET_MAX_WORDS:
        raise LLMError("Cụm từ còn dài", retryable=True)


async def vet_phrase(model: str, en: str, vi: str, lines: list[dict]) -> dict | None:
    """Make a saved phrase right in meaning, tone and grammar, and as short as it can be; None if it is not worth
    a card."""
    if SLOT.search(en):
        return {"en": en, "vi": vi}  # A sentence pattern is already short, and its [slots] must stay.
    chat = chat_lines(lines)
    messages = [
        {"role": "system", "content": VET_PROMPT},
        {
            "role": "user",
            "content": f"Chat: {chat}\nCard: en {json.dumps(en, ensure_ascii=False)} | "
            f"vi {json.dumps(vi, ensure_ascii=False)}",
        },
    ]
    data = await complete_json(
        model,
        messages,
        VET_SCHEMA,
        "vet",
        temperature=0.2,
        max_tokens=250,
        check=partial(check_vet, en=en),
        prefer=prefer_short_phrase,
    )
    # Only a name, one everyday word or garbled text is dropped: an expression the learner chose, mistakes and all,
    # is fixed and kept, whatever the model says.
    if not data.get("keep") and not expression(en):
        return None
    fixed = str(data["en"]).strip() or en
    if not related(fixed, en):
        # Words from the chat instead of the card's own: the card would stop teaching what the learner chose.
        return {"en": en, "vi": vi or await translate(model, en)}
    return {"en": fixed, "vi": str(data["vi"]).strip() or vi or await translate(model, fixed)}


CARD_SCHEMA = {
    "type": "object",
    "properties": {
        "is_error": {"type": "boolean"},
        "wrong": {"type": "string"},
        "right": {"type": "string"},
        "sentence": {"type": "string"},
        "fixed_sentence": {"type": "string"},
        "also_right": {"type": "array", "items": {"type": "string"}},
        "explain_vi": {"type": "string"},
        "category": {"type": "string", "enum": GRAMMAR_CATEGORIES},
    },
    "required": ["is_error", "wrong", "right", "sentence", "fixed_sentence", "also_right", "explain_vi", "category"],
}


CARD_PROMPT = (
    """You prepare a review card from one mistake a Vietnamese learner made in a chat. You get their
message (it may mix Vietnamese and English) and the part a tutor flagged, with the tutor's fix, and often the
chat before it: use it to know what the learner meant and what they were answering. The tutor is a small model
and is sometimes wrong. Return JSON:
- is_error: true only if the flagged English is really wrong (grammar, tense, agreement, article,
  preposition, word order, spelling, a wrong word). false if it was already correct English and the fix is
  just another way to say it or changes the meaning.
- wrong: the shortest part of their message that contains the mistake, copied exactly (a few words, enough
  to see the mistake).
- right: that part corrected, changing as little as possible and keeping what the learner meant. Change only
  the words that are wrong: never swap a correct word for another one you like better ("It's make sense" ->
  "It makes sense", not "That's logical").
- sentence: one short, clear English sentence for the card (at most 15 words): only the clause around the
  mistake, with what gives the rule away (a time word, the subject). Translate any Vietnamese into simple
  English and fix every other mistake, but keep `wrong` in it exactly as written, with its mistake.
- fixed_sentence: `sentence` with `wrong` replaced by `right`.
- also_right: other correct ways to fix the same part, just as small (another tense or form that also fits),
  so a learner who writes one of them is right too. Each must keep what the learner meant: a word in another
  form that changes the meaning is not another fix (an -ing adjective for an -ed one: "excited" is how you feel,
  "exciting" is what excites others). Empty if there is no other good fix, which is the usual case.
- explain_vi: one or two short Vietnamese sentences on the grammar rule only (no style advice), pointing at
  the clue in the sentence (a time word, the subject, the noun), and naming the other fixes if there are any.
  Say the rule correctly; do not invent rules.
- category: the kind of mistake:
"""
    + GRAMMAR_GUIDE
    + """
If is_error is false, the other fields can be empty (category "grammar")."""
)


CARD_EXAMPLES = [
    (
        "Last week our team have a meeting với khách hàng about new feature",
        "have a meeting",
        "had a meeting",
        {
            "is_error": True,
            "wrong": "our team have a meeting",
            "right": "our team had a meeting",
            "sentence": "Last week our team have a meeting with the client about the new feature.",
            "fixed_sentence": "Last week our team had a meeting with the client about the new feature.",
            "also_right": [],
            "explain_vi": "Có Last week (tuần trước) nên việc đã xảy ra, dùng quá khứ đơn: had.",
            "category": "past",
        },
    ),
    (
        "ok, the new build is crash again trên staging",
        "is crash",
        "is crashing",
        {
            "is_error": True,
            "wrong": "the new build is crash",
            "right": "the new build is crashing",
            "sentence": "The new build is crash again on staging.",
            "fixed_sentence": "The new build is crashing again on staging.",
            "also_right": ["the new build crashed", "the new build crashes"],
            "explain_vi": "Sau is không dùng động từ nguyên mẫu: dùng is crashing (đang xảy ra), hoặc bỏ is: "
            "crashed (vừa xảy ra), crashes (hay xảy ra).",
            "category": "verb_form",
        },
    ),
    (
        "I usually go to the office by motorbike, mất khoảng 20 phút",
        "go to the office by motorbike",
        "ride my motorbike to the office",
        {
            "is_error": False,
            "wrong": "",
            "right": "",
            "sentence": "",
            "fixed_sentence": "",
            "also_right": [],
            "explain_vi": "",
            "category": "grammar",
        },
    ),
]


def card_input(message: str, wrong: str, right: str, lines: list[dict] = ()) -> str:
    # The chat before shows what the learner was answering, so the card keeps what they meant.
    chat = f"Chat before: {chat_lines(lines[:-1])}\n" if len(lines) > 1 else ""
    return f"{chat}Message: {message}\nFlagged: {wrong}\nTutor's fix: {right}"


def check_prepared_card(data: dict) -> None:
    if len(str(data.get("explain_vi", ""))) > 400:
        raise LLMError("Model chuẩn bị thẻ bị lỗi", retryable=True)


async def prepare_card(
    model: str, message: str, wrong: str, right: str, natural: str = "", lines: list[dict] = ()
) -> dict | None:
    """Check a saved mistake and build its review card; None means it was not a real mistake. natural is the
    message rewritten in natural English when it was graded, the fallback for the card's sentences."""
    examples = "\n\n".join(
        f"{card_input(msg, w, r)}\nJSON: {json.dumps(answer, ensure_ascii=False)}"
        for msg, w, r, answer in CARD_EXAMPLES
    )
    messages = [
        {"role": "system", "content": f"{CARD_PROMPT}\n\nExamples:\n\n{examples}"},
        {"role": "user", "content": card_input(message or wrong, wrong, right, lines)},
    ]
    data = await complete_json(
        model, messages, CARD_SCHEMA, "card", temperature=0.2, max_tokens=600, check=check_prepared_card
    )
    if not data.get("is_error"):
        return None
    card = {k: str(data.get(k, "")).strip() for k in ("wrong", "right", "sentence", "fixed_sentence", "explain_vi")}
    card["also_right"] = [
        a.strip() for a in data.get("also_right") or [] if isinstance(a, str) and a.strip().isascii() and a.strip()
    ][:3]
    card["category"] = data.get("category") if data.get("category") in GRAMMAR_CATEGORIES else "grammar"
    # Keep the model's version only where it holds together; otherwise fall back to what was saved.
    if not real_fix(card["wrong"], card["right"], message or wrong) or not similar(card["wrong"], card["right"]):
        card["wrong"], card["right"] = wrong, right
    # The flagged part may run into Vietnamese ("it help us detect sớm hơn"): keep its English.
    card["wrong"] = english_part(card["wrong"]) or card["wrong"]
    if not english_with(card["sentence"], card["wrong"]):
        # Small models often leave the Vietnamese in. The natural rewrite is all English: take its sentence with
        # the fix and put the mistake back. Else the learner's own sentence, if it is all English.
        fixed = sentence_with(natural, card["right"])
        own = sentence_with(message, card["wrong"])
        card["sentence"], card["fixed_sentence"] = (
            (replace_first(fixed, card["right"], card["wrong"]), fixed) if fixed else (own, "")
        )
    if not english_with(card["fixed_sentence"], card["right"]) and contains(card["sentence"], card["wrong"]):
        # The model left it out: the card's sentence with the fix in place.
        card["fixed_sentence"] = replace_first(card["sentence"], card["wrong"], card["right"])
    if not english_with(card["fixed_sentence"], card["right"]):
        card["fixed_sentence"] = ""
    elif contains(card["fixed_sentence"], card["right"]):
        # One card, one mistake: the sentence is the fixed one with only the practised part put back, so another
        # mistake left in it never decides the grade of an answer that fixes this one.
        card["sentence"] = replace_first(card["fixed_sentence"], card["right"], card["wrong"])
    if hint := spelling_hint(card["wrong"], card["right"]):
        card["explain_vi"], card["category"] = hint, "spelling"
    card["also_right"] = await vet_alternatives(model, card)
    return card


ALSO_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "sentence": {"type": "string"},
                    "grammatical": {"type": "boolean"},
                    "same_meaning": {"type": "boolean"},
                },
                "required": ["sentence", "grammatical", "same_meaning"],
            },
        }
    },
    "required": ["items"],
}


PARAPHRASE_PROMPT = """You check other ways to say a sentence, shown to an English learner as model English. You get the
reference sentence and candidates that say it in other words, some more casual, some more polite. For each candidate,
in order:
- sentence: the candidate, copied.
- grammatical: is it correct English a native speaker would really say? false for any mistake, and for word-for-word
  or textbook English.
- same_meaning: does it say what the reference says: the same action and time, the same stance (a request stays a
  request, a dislike a dislike), and the same people doing and getting things? Another tone is fine; another
  meaning, even a close one, is false."""


ALSO_PROMPT = """You check the other answers a grammar flashcard accepts. You get the reference sentence (the learner's
mistake fixed) and candidate sentences where the same mistake was fixed another way. For each candidate, in order:
- sentence: the candidate, copied.
- grammatical: is it correct, natural English?
- same_meaning: does it say what the reference says: the same action, the same time frame (another tense is fine when
  the sentence allows it), the same person doing it? A word in another form that changes the meaning is false (an
  -ing adjective for an -ed one: "I was excited" is a feeling, "I was exciting" says you excited others)."""


async def vet_alternatives(model: str, card: dict) -> list[str]:
    """The card's other fixes that keep the sentence right and its meaning: each is accepted without a model check
    when the learner writes it, so a wrong one would tell the learner a wrong answer is right. Dropped all when the
    check fails, since the model then grades those answers itself."""
    also = [a for a in card["also_right"] if plain(a) != plain(card["right"])]
    sentence = card["sentence"] or card["wrong"]
    reference = card["fixed_sentence"] or card["right"]
    if not also or not contains(sentence, card["wrong"]):
        return also
    candidates = [replace_first(sentence, card["wrong"], a) for a in also]
    good = await right_and_same(model, ALSO_PROMPT, reference, candidates)
    return [a for a, ok in zip(also, good or [], strict=False) if ok]


async def right_and_same(model: str, prompt: str, reference: str, candidates: list[str]) -> list[bool] | None:
    """For each candidate sentence, whether it is correct English that says what the reference says, all in one
    call; None when the check fails."""
    listed = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(candidates))
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": f"Reference: {reference}\nCandidates:\n{listed}"},
    ]
    try:
        data = await complete_json(model, messages, ALSO_SCHEMA, "also", temperature=0.1, max_tokens=300)
    except LLMError:
        return None
    items = [i for i in data.get("items") or [] if isinstance(i, dict)]
    if len(items) != len(candidates):
        return None
    return [right_and_same_item(i) for i in items]


def right_and_same_item(data: dict) -> bool:
    """A judged sentence that is correct English and says what the reference says."""
    return data.get("grammatical") is True and data.get("same_meaning") is True


CLASSIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "integer"}, "category": {"type": "string", "enum": GRAMMAR_CATEGORIES}},
                "required": ["id", "category"],
            },
        }
    },
    "required": ["items"],
}


async def classify_mistakes(model: str, mistakes: list[dict]) -> dict[int, str]:
    """The fine kind of saved mistakes that only have a coarse one, so weak points mean something."""
    listing = "\n".join(f'{m["id"]}: "{m["wrong"]}" -> "{m["right"]}"' for m in mistakes)
    messages = [
        {
            "role": "system",
            "content": "You sort an English learner's mistakes by kind. For each line (id: wrong -> right), give "
            f"its id and the kind:\n{GRAMMAR_GUIDE}\nReturn JSON with every id.",
        },
        {"role": "user", "content": listing},
    ]
    data = await complete_json(model, messages, CLASSIFY_SCHEMA, "classify", temperature=0.1, max_tokens=900)
    ids = {m["id"] for m in mistakes}
    return {
        x["id"]: x["category"] for x in data["items"] if x.get("id") in ids and x.get("category") in GRAMMAR_CATEGORIES
    }

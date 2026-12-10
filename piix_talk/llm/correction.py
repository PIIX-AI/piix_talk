"""Correcting the learner's message: the tutor's correction, a second pass that checks each fix like a teacher, and
the clean-up that drops fixes which are not real mistakes."""

import json
import re
from functools import partial

from ..cast import REGISTERS, speaker_name
from ..text import (
    PLACEHOLDER,
    contains,
    contains_words,
    has_words,
    kept_as_is,
    merge_overlapping,
    normalize,
    overlaps,
    real_fix,
    repeats_neighbours,
    replace_first,
    spelling_hint,
    strip_accents,
    taken_in,
    without_fix,
)
from .lmstudio import LLMError, complete_json
from .profiles import profiles
from .rules import CATEGORIES, CHAT_GRAMMAR_CATEGORIES, CHAT_GRAMMAR_GUIDE, GRAMMAR_CATEGORIES

FEEDBACK_SCHEMA = {
    "type": "object",
    "properties": {
        "natural": {"type": "string"},
        "vi_phrases": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"vi": {"type": "string"}, "en": {"type": "string"}},
                "required": ["vi", "en"],
            },
        },
        "errors": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "enum": CHAT_GRAMMAR_CATEGORIES},
                    "wrong": {"type": "string"},
                    "right": {"type": "string"},
                    "explain_vi": {"type": "string"},
                },
                "required": ["category", "wrong", "right", "explain_vi"],
            },
        },
        "note": {
            "type": "object",
            "properties": {
                "has_issue": {"type": "boolean"},
                "category": {"type": "string", "enum": CATEGORIES},
                "wrong": {"type": "string"},
                "right": {"type": "string"},
                "explain_vi": {"type": "string"},
            },
            "required": ["has_issue", "category", "wrong", "right", "explain_vi"],
        },
    },
    "required": ["natural", "vi_phrases", "errors", "note"],
}


def feedback_prompt(register: str) -> str:
    return f"""You are an English coach for a Vietnamese learner. You get the last thing their chat
partner said (for context) and the learner's message, which mixes English and Vietnamese. Only analyse
the learner's message. Target register: {REGISTERS[register]}.

Return JSON:
- natural: how a native speaker would actually say the learner's whole message in this situation and
  register. Not a literal fix: use everyday words and phrasal verbs ("pick the kids up", not "take the
  children back"; "it was packed", not "there were very many people"; "it slipped my mind", not "I
  forgot to remember it"). Keep their meaning, their details and roughly their length. Translate every
  Vietnamese part. If it's already natural, return it with only the mistakes fixed: never add filler or
  emphasis words (really, just, actually). Plain text only, no markdown or asterisks.
- vi_phrases: every Vietnamese chunk in their message (only the Vietnamese words, never the English words
  around them), each paired with the English you used for it in `natural`. Empty if there is none.
- errors: every grammar or spelling mistake in the English words they wrote (verb forms, subject-verb
  agreement, tense, missing do/does/did, plurals, articles, prepositions, word order, question form,
  spelling, missing words). Go through the message clause by clause and list them all: a message often has
  two or three. Check the verb of every clause on its own, also both halves of an if/when sentence: fixing one
  clause does not make the other right. Only things that make the English wrong, not words that are correct but
  less natural. Test each one: would an English teacher mark the original wrong? "kind of busy", "I've already
  sent it", "it got moved up", "it's not my thing" are correct: a wording you like better goes in `natural`,
  never in errors. Full forms and casual or contracted forms (want to / wanna, I am / I'm, yes / yeah) are both correct.
  explain_vi is one short Vietnamese sentence. Empty if their English is grammatically correct.
- note: the ONE most useful thing to learn: usually the most important item of `errors`; if there are no
  errors, a word choice or register tip; or nothing. Rules for errors and note:
  - "wrong" is copied exactly from their message and contains English they wrote; "right" is the fixed
    version of the same words and must be different from "wrong". Put back in the message, "right" must leave
    that part fully correct: take in the words around the mistake that change too, and add a missing word
    ("I'm waiting you" -> "I'm waiting for you", not "I'm waiting"). "right" keeps what they meant: fix the
    grammar, never swap in a word with another meaning ("I worried the deadline" -> "I was worried about
    the deadline", not "I missed the deadline").
  - Vietnamese parts are not mistakes (vi_phrases covers them). Ignore capitals and punctuation.
  - Prefer real errors (verb forms, subject-verb agreement, missing do/does/did, plurals, articles,
    prepositions, word choice) over style. Only call it a tense error when the message shows the time.
  - category is the most specific kind:
{CHAT_GRAMMAR_GUIDE}
    For the note only, correct English that could be said better is word_choice, collocation or register.
  - explain_vi: one or two short Vietnamese sentences explaining the rule.
  - If there is nothing worth noting: has_issue false, category "other", other fields empty."""


# Worked examples in the system prompt: small models copy a pattern better than they follow rules. (Passed as
# earlier chat turns instead, gemma-4-26b-a4b often answers with garbage like "natural": "];".)
FEEDBACK_EXAMPLES = [
    (
        "How's the new apartment?",
        "It is very rộng but the rent is quite đắt, and my neighbor always make noise at night",
        {
            "natural": "It's really spacious, but the rent's pretty steep, and my neighbor's always making noise "
            "at night.",
            "vi_phrases": [{"vi": "rộng", "en": "spacious"}, {"vi": "đắt", "en": "steep"}],
            "errors": [
                {
                    "category": "agreement",
                    "wrong": "my neighbor always make noise",
                    "right": "my neighbor always makes noise",
                    "explain_vi": "Chủ ngữ số ít nên động từ thêm -s.",
                }
            ],
            "note": {
                "has_issue": True,
                "category": "agreement",
                "wrong": "my neighbor always make noise",
                "right": "my neighbor always makes noise",
                "explain_vi": "Chủ ngữ số ít (my neighbor) ở thì hiện tại đơn thì động từ phải thêm -s: makes.",
            },
        },
    ),
    (
        "Did you get a chance to look at the report?",
        "Yes, I read it yesterday. I think we should gửi cho khách hàng trước thứ hai",
        {
            "natural": "Yes, I went through it yesterday. I think we should send it to the client before Monday.",
            "vi_phrases": [
                {"vi": "gửi cho khách hàng", "en": "send it to the client"},
                {"vi": "trước thứ hai", "en": "before Monday"},
            ],
            "errors": [],
            "note": {"has_issue": False, "category": "other", "wrong": "", "right": "", "explain_vi": ""},
        },
    ),
    (
        "The client wants to add two more features before launch.",
        "I'm not sure we can do that. Our budget is pretty limitted",
        {
            "natural": "I'm not sure we can do that. Our budget is pretty limited.",
            "vi_phrases": [],
            "errors": [
                {"category": "spelling", "wrong": "limitted", "right": "limited", "explain_vi": "Chỉ có một chữ t."}
            ],
            "note": {
                "has_issue": True,
                "category": "spelling",
                "wrong": "limitted",
                "right": "limited",
                "explain_vi": "Viết đúng là limited (thừa chữ t).",
            },
        },
    ),
    (
        "How was your trip to Da Lat?",
        "It was great, we goes to many cafe and the weather is very lạnh",
        {
            "natural": "It was great! We went to a bunch of cafés, and the weather was really cold.",
            "vi_phrases": [{"vi": "lạnh", "en": "cold"}],
            "errors": [
                {
                    "category": "past",
                    "wrong": "we goes",
                    "right": "we went",
                    "explain_vi": "Chuyện đã qua nên dùng quá khứ.",
                },
                {
                    "category": "plural",
                    "wrong": "many cafe",
                    "right": "many cafes",
                    "explain_vi": "Sau many danh từ phải ở số nhiều.",
                },
                {
                    "category": "past",
                    "wrong": "the weather is",
                    "right": "the weather was",
                    "explain_vi": "Kể chuyến đi đã qua nên dùng was.",
                },
            ],
            "note": {
                "has_issue": True,
                "category": "past",
                "wrong": "we goes",
                "right": "we went",
                "explain_vi": "Chuyến đi đã xong (It was great) nên dùng quá khứ: we went. "
                "Ở hiện tại cũng phải là we go, không thêm -es sau we.",
            },
        },
    ),
]


def feedback_input(partner: str, learner: str) -> str:
    return f"Chat partner said: {partner}\nLearner wrote: {learner}"


def feedback_messages(conv: dict, user_text: str) -> list[dict]:
    # Everything said since the learner last wrote, with names in a channel where several people talk.
    said = []
    for m in reversed(conv["messages"]):
        if m["role"] == "user":
            break
        said.insert(0, f"{speaker_name(m)}: {m['content']}" if conv.get("channel") else m["content"])
    last_ai = " ".join(said)
    examples = "\n\n".join(
        f"{feedback_input(partner, learner)}\nJSON: {json.dumps(answer, ensure_ascii=False)}"
        for partner, learner, answer in FEEDBACK_EXAMPLES
    )
    return [
        {"role": "system", "content": f"{feedback_prompt(conv['register'])}\n\nExamples:\n\n{examples}"},
        {"role": "user", "content": feedback_input(last_ai, user_text)},
    ]


def check_feedback(data: dict, *, user_text: str) -> None:
    natural = str(data.get("natural", ""))
    note = data.get("note") or {}
    explain = str(note.get("explain_vi", ""))
    broken = (
        not re.search(r"[A-Za-z]{2}", natural)
        or len(natural) > 3 * len(user_text) + 40
        or len(explain) > 400
        or any(len(str(e.get("explain_vi", ""))) > 300 for e in data.get("errors") or [] if isinstance(e, dict))
        # A placeholder fix ("[something else]") means the model lost track; dropping it would wrongly
        # show the sentence as correct.
        or any(
            re.search(PLACEHOLDER, str(x.get("right", "")))
            for x in [note if note.get("has_issue") else {}, *(data.get("errors") or [])]
            if isinstance(x, dict)
        )
    )
    if broken:
        raise LLMError("Model sửa câu bị lỗi", retryable=True)


async def proofread(model: str, conv: dict, text: str) -> str:
    """The text with the mistakes the learner's correction would find fixed; unchanged if that check fails."""
    try:
        feedback = clean_feedback(await correction(model, conv, text), text)
    except LLMError:
        return text
    for e in feedback["errors"]:
        text = replace_first(text, e["wrong"], e["right"])
    return text


def clean_errors(data: dict, user_text: str) -> list[dict]:
    natural = str(data.get("natural") or "")
    errors, seen = [], set()
    for e in data.get("errors") or []:
        if not isinstance(e, dict):
            continue
        wrong, right = str(e.get("wrong", "")).strip(), str(e.get("right", "")).strip()
        wrong = taken_in(user_text, wrong, right)
        key = normalize(wrong)
        if key in seen or not real_fix(wrong, right, user_text) or kept_as_is(natural, wrong, right):
            continue
        seen.add(key)
        category = e.get("category") if e.get("category") in GRAMMAR_CATEGORIES else "grammar"
        explain = str(e.get("explain_vi", "")).strip()[:300]
        errors.append({"category": category, "wrong": wrong, "right": right, "explain_vi": explain})
    errors = merge_overlapping(errors)
    for e in errors:
        if hint := spelling_hint(e["wrong"], e["right"]):
            e["category"], e["explain_vi"] = "spelling", hint
    return errors[:5]


def clean_feedback(data: dict, user_text: str) -> dict:
    note = data.get("note") or {}
    wrong = str(note.get("wrong", "")).strip()
    right = str(note.get("right", "")).strip()
    # Small models sometimes "correct" a phrase into itself or into a placeholder, or flag words their own
    # natural rewrite keeps; that is not worth saving.
    has_issue = (
        bool(note.get("has_issue"))
        and real_fix(wrong, right, user_text)
        and not kept_as_is(str(data.get("natural") or ""), wrong, right)
    )
    category = note.get("category") if has_issue and note.get("category") in CATEGORIES else "other"
    explain = str(note.get("explain_vi", "")).strip()
    if has_issue and (hint := spelling_hint(wrong, right)):
        category, explain = "spelling", hint
    errors = clean_errors(data, user_text)
    if has_issue and category in GRAMMAR_CATEGORIES and not any(overlaps(e["wrong"], wrong) for e in errors):
        errors.insert(0, {"category": category, "wrong": wrong, "right": right, "explain_vi": explain})
    if errors and not (has_issue and any(overlaps(e["wrong"], wrong) for e in errors)):
        # A grammar mistake outranks a note on wording: the learner retypes the main point, and "a lot of" -> "a ton
        # of" must not stand in for "I go" -> "I went". So when the note picks none of the mistakes (or nothing at
        # all), the first mistake becomes the main note, and wording is only the main point of a sentence with no
        # grammar mistake.
        main = errors[0]
        has_issue, category, wrong, right = True, main["category"], main["wrong"], main["right"]
        explain = main.get("explain_vi", "")
    # The main mistake is one: the first the note is about (a note spanning two mistakes marks only the first).
    main = next((e for e in errors if has_issue and overlaps(e["wrong"], wrong)), None)
    for e in errors:
        e["main"] = e is main
    return {
        # Models sometimes mark emphasis with markdown; the UI shows plain text.
        "natural": re.sub(r"[*`]", "", str(data.get("natural") or user_text)).strip(),
        # Keep only Vietnamese chunks the learner really typed; models sometimes invent, garble or
        # include plain English chunks.
        "vi_phrases": [
            {"vi": str(p.get("vi", "")).strip(), "en": str(p.get("en", "")).strip()}
            for p in data.get("vi_phrases") or []
            if isinstance(p, dict)
            and str(p.get("en", "")).strip()
            and str(p.get("vi", "")).strip()
            and str(p.get("vi", "")).strip().lower() in user_text.lower()
            and not str(p.get("vi", "")).isascii()
            # A name like "Bánh Mì" -> "Banh Mi" is not vocabulary.
            and strip_accents(str(p.get("vi", ""))) != strip_accents(str(p.get("en", "")))
        ],
        "errors": errors,
        "note": {
            "has_issue": has_issue,
            "category": category,
            "wrong": wrong if has_issue else "",
            "right": right if has_issue else "",
            "explain_vi": explain if has_issue else "",
            # The rule as the learner reads it while fixing the mistake: without the fixed words.
            "hint_vi": without_fix(explain, wrong, right) if has_issue else "",
        },
    }


def feedback_call(model: str, conv: dict, user_text: str, temperature: float = 0.2):
    return complete_json(
        model,
        feedback_messages(conv, user_text),
        FEEDBACK_SCHEMA,
        "feedback",
        temperature=temperature,
        max_tokens=500,
        check=partial(check_feedback, user_text=user_text),
    )


# Each flagged part copied, then the rule it breaks, then the verdict: naming the rule first is what makes the model
# notice a "mistake" that is only a rewording. (A field called "wrong" got filled with "false" or "no".)
VERIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "original": {"type": "string"},
                    "broken_rule": {"type": "string"},
                    "verdict": {"type": "string", "enum": ["ungrammatical", "correct_english"]},
                    "full_fix": {"type": "string"},
                },
                "required": ["original", "broken_rule", "verdict", "full_fix"],
            },
        }
    },
    "required": ["items"],
}


VERIFY_PROMPT = """You check an English coach's corrections of a learner's chat message, like a careful English teacher
marking a grammar test. For each flagged part, decide whether the learner's original words break a rule of standard
English grammar or usage, or are correct English that the coach only reworded.
- original: the learner's words, copied.
- broken_rule: the rule of English the original breaks, in a few English words ("third person -s", "past tense for
  a past time", "no article before a plural in general", "an before a vowel", "no to after can"), or "none" when
  careful native speakers write the original exactly like this and the fix only says it another way. The coach's
  reason is given but may be wrong: a fix can make a correct sentence worse.
- verdict: "ungrammatical" when the original breaks that rule, "correct_english" when broken_rule is "none".
- full_fix: for an ungrammatical one, what the original should be replaced by so that this part of the message
  reads fully correct. Each flag shows how the message would read with the coach's fix: if a word is still
  missing or wrong there (a preposition, an article, a verb form), add or change it; otherwise repeat the coach's
  fix. Empty for correct_english.
Casual and idiomatic English is correct: contractions, informal words, idioms, phrasal verbs."""


def flagged_fixes(data: dict, user_text: str) -> list[dict]:
    """The grammar fixes in a raw correction worth checking again: its errors, and its note when that is a grammar
    mistake. Fixes the cleaning drops anyway (not the learner's words, contradicted by the natural rewrite) and
    spelling fixes (a near-identical word is a real mistake) are left out."""
    note = data.get("note") or {}
    natural = str(data.get("natural") or "")
    items = [e for e in data.get("errors") or [] if isinstance(e, dict)]
    if note.get("has_issue") and note.get("category") in GRAMMAR_CATEGORIES:
        items.append(note)
    seen, out = set(), []
    for e in items:
        wrong, right = str(e.get("wrong", "")), str(e.get("right", ""))
        key = normalize(wrong)
        if (
            key
            and key not in seen
            and real_fix(wrong, right, user_text)
            and not kept_as_is(natural, wrong, right)
            and not spelling_hint(wrong, right)
        ):
            seen.add(key)
            out.append(e)
    return out


async def verify_fixes(model: str, user_text: str, data: dict) -> dict:
    """Drop the "mistakes" that are correct English the model would only word differently ("a bit tired" -> "kind
    of tired"). Asked on its own, made to name the rule that is broken, the model tells these apart far better
    than while writing the whole correction. If the check fails, the correction stands as it was."""
    fixes = flagged_fixes(data, user_text)
    if not fixes:
        return data
    listed = "\n".join(
        f'{i + 1}. "{e.get("wrong", "")}" -> "{e.get("right", "")}" (coach\'s reason: {e.get("explain_vi", "")}) '
        f"(the message would read: "
        f'"{replace_first(user_text, str(e.get("wrong", "")), str(e.get("right", "")))}")'
        for i, e in enumerate(fixes)
    )
    messages = [
        {"role": "system", "content": VERIFY_PROMPT},
        {"role": "user", "content": f"Message: {user_text}\nFlagged:\n{listed}"},
    ]
    try:
        checked = await complete_json(model, messages, VERIFY_SCHEMA, "verify", temperature=0.1, max_tokens=300)
    except LLMError:
        return data
    items = [i for i in checked.get("items") or [] if isinstance(i, dict)]
    if len(items) != len(fixes):
        return data
    # Per flagged part: None to drop it (correct English), or the words and the fix that leave it fully correct
    # ("like listen" -> "like listening" is completed to "like listening to"; a wrong word next to the flagged
    # ones joins them).
    found: dict[str, tuple[str, str] | None] = {}
    for e, i in zip(fixes, items, strict=True):
        wrong, right = str(e.get("wrong", "")), str(e.get("right", ""))
        full = str(i.get("full_fix", "")).strip()
        original = str(i.get("original", "")).strip()
        # A wider original is taken only when it holds the flagged words and is really in the message.
        span = original if contains_words(original, wrong) and contains(user_text, original) else wrong
        if i.get("verdict") == "correct_english":
            found[normalize(wrong)] = None
        elif (
            full
            and normalize(full) != normalize(right)
            and real_fix(span, full, user_text)
            and not repeats_neighbours(user_text, span, full)
        ):
            found[normalize(wrong)] = (span, full)
    if not found:
        return data
    errors = [fix for e in data.get("errors") or [] if isinstance(e, dict) and (fix := checked_fix(e, found))]
    note = data.get("note") or {}
    if normalize(str(note.get("wrong", ""))) in found:
        if (fix := checked_fix(note, found)) is not None:
            note = fix
        elif note.get("category") in GRAMMAR_CATEGORIES:
            note = {"has_issue": False, "category": "other", "wrong": "", "right": "", "explain_vi": ""}
    return {**data, "errors": errors, "note": note}


def checked_fix(e: dict, found: dict) -> dict | None:
    """A fix after the second look: as it was when not looked at again, the better span and fix the second look
    found, or None when that look found the English already correct."""
    key = normalize(str(e.get("wrong", "")))
    if key not in found:
        return e
    return None if found[key] is None else {**e, "wrong": found[key][0], "right": found[key][1]}


# The message is read once more with its fixes in. A small model correcting a whole message stops at the first
# mistake it finds ("If you will send me the file, I check it" keeps "I check"), or fixes a word and leaves the
# words around it wrong ("a new equipments" -> "a new equipment"). Read as the corrected text, the leftover mistake
# is the only one there, and it stands out.
REREAD_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "original": {"type": "string"},
                    "broken_rule": {"type": "string"},
                    "verdict": {"type": "string", "enum": ["ungrammatical", "correct_english"]},
                    "full_fix": {"type": "string"},
                    "category": {"type": "string", "enum": CHAT_GRAMMAR_CATEGORIES},
                    "explain_vi": {"type": "string"},
                },
                "required": ["original", "broken_rule", "verdict", "full_fix", "category", "explain_vi"],
            },
        }
    },
    "required": ["items"],
}


REREAD_PROMPT = """You proofread a chat message that a learner of English wrote and a coach already corrected, like a
careful English teacher marking a grammar test. Read it clause by clause and find what is still wrong: a verb form
after a modal or an auxiliary, a tense that does not fit a time word or an if-clause, a missing or extra article,
preposition or to, a plural or a countable noun used the wrong way.
- items: one per part that still breaks a rule, none when the message is correct now.
- original: the words of the message that are wrong, copied exactly, with the words they belong with.
- broken_rule: the rule of standard English they break, in a few English words.
- verdict: "ungrammatical", or "correct_english" when on a closer look no rule is broken.
- full_fix: what the original should be replaced by.
- category: the kind of mistake.
- explain_vi: one short Vietnamese sentence on the rule.
Casual and idiomatic English is correct: contractions, informal words, dropped subjects in chat ("sounds good"),
idioms and phrasal verbs. Do not reword what is already correct."""


def applied(user_text: str, errors: list[dict]) -> str:
    """The message with the fixes put in, in order."""
    for e in errors:
        user_text = replace_first(user_text, str(e.get("wrong", "")), str(e.get("right", "")))
    return user_text


def traced_back(original: str, errors: list[dict]) -> tuple[str, list[dict]]:
    """The learner's own words behind a part of the corrected message, and the fixes that part takes in."""
    taken = [e for e in errors if str(e.get("right", "")).strip() and contains(original, str(e["right"]))]
    for e in taken:
        original = replace_first(original, str(e["right"]), str(e.get("wrong", "")))
    return original, taken


def reread_fix(item: dict, user_text: str, errors: list[dict]) -> tuple[dict | None, list[dict]]:
    """A leftover mistake as a fix of the learner's message, and the earlier fixes it replaces; or a fix whose
    words are still wrong, with the leftover put into it."""
    original, full = str(item.get("original", "")).strip(), str(item.get("full_fix", "")).strip()
    if item.get("verdict") != "ungrammatical" or not original or not full or normalize(original) == normalize(full):
        return None, []
    inside = next((e for e in errors if contains(str(e.get("right", "")), original)), None)
    if inside is not None:
        return {**inside, "right": replace_first(str(inside["right"]), original, full)}, [inside]
    wrong, taken = traced_back(original, errors)
    if not real_fix(wrong, full, user_text) or repeats_neighbours(user_text, wrong, full):
        return None, []
    explain = str(item.get("explain_vi", "")).strip()
    category = item.get("category") if item.get("category") in GRAMMAR_CATEGORIES else "grammar"
    return {"category": category, "wrong": wrong, "right": full, "explain_vi": explain}, taken


async def reread(model: str, user_text: str, data: dict) -> dict:
    """The correction with what reading the corrected message again still finds wrong; as it was if that fails."""
    errors = [e for e in data.get("errors") or [] if isinstance(e, dict)]
    corrected = applied(user_text, errors)
    messages = [
        {"role": "system", "content": REREAD_PROMPT},
        {"role": "user", "content": f"Message as corrected: {corrected}"},
    ]
    try:
        checked = await complete_json(model, messages, REREAD_SCHEMA, "reread", temperature=0.1, max_tokens=400)
    except LLMError:
        return data
    note = data.get("note") or {}
    for item in [i for i in checked.get("items") or [] if isinstance(i, dict)]:
        fix, replaced = reread_fix(item, user_text, errors)
        if fix is None:
            continue
        errors = [e for e in errors if all(e is not r for r in replaced)] + [fix]
        if any(normalize(str(r.get("wrong", ""))) == normalize(str(note.get("wrong", ""))) for r in replaced):
            # The note was about a fix this one takes in: it is about this one now.
            note = {**fix, "has_issue": True}
    return {**data, "errors": errors, "note": note}


async def correction(model: str, conv: dict, user_text: str, temperature: float = 0.2) -> dict:
    """The raw correction of a learner message, with its mistakes checked once more. Even the strongest local model
    sometimes flags correct English it would word differently ("buys coffee" -> "buys the coffee")."""
    data = await verify_fixes(model, user_text, await feedback_call(model, conv, user_text, temperature))
    return await reread(model, user_text, data) if profiles.of(model).reread else data


def skipped_feedback(user_text: str) -> dict:
    return {**clean_feedback({}, user_text), "skipped": True}


async def grade(model: str, conv: dict, user_text: str) -> dict:
    """Correct one learner message again, after the first try failed or looked wrong. Sampling hotter gives a
    different answer instead of repeating the first one."""
    if not has_words(user_text):
        return skipped_feedback(user_text)
    return clean_feedback(await correction(model, conv, user_text, temperature=0.5), user_text)

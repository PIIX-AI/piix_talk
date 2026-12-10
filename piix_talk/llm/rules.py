"""Rules every prompt shares: the grammar mistake categories, how Vietnamese translations should sound, the native
chat style, and how much chat history a prompt gets."""

# Kinds of mistake that make a sentence wrong, fine enough that the learner sees which rule they keep breaking.
GRAMMAR_KINDS = {
    "agreement": "the verb does not match its subject (he go, they was).",
    "plural": "a countable noun that should be plural, or the reverse (two week, many cafe).",
    "past": "present used for something that already happened (yesterday I fix it).",
    "perfect": "past simple vs present perfect (I finished it already vs I've finished it).",
    "tense": "any other wrong tense (future, continuous; a main clause about the future after an if/when clause).",
    "verb_form": "to + verb, -ing, or the base form after a modal (want go, can to do, avoid to say).",
    "article": "a missing or wrong a/an/the.",
    "preposition": "a missing or wrong preposition (in Monday, discuss about).",
    "word_order": "word order, including how a question is formed (What you want?).",
    "missing_word": "a word left out (I busy).",
    "pronoun": "a wrong pronoun (me go, him is).",
    "spelling": "a misspelled word (extra, missing or swapped letters).",
    "word_form": "the right word in the wrong form for its place: an -ing adjective for an -ed one or the reverse\n"
    "    (excited/exciting), a noun or verb where an adjective or adverb belongs (she is confidence, drive careful).",
    "grammar": "only when none of these fits.",
}


GRAMMAR_CATEGORIES = list(GRAMMAR_KINDS)


def grammar_guide(categories: list[str]) -> str:
    return "\n".join(f"  - {c}: {GRAMMAR_KINDS[c]}" for c in categories)


GRAMMAR_GUIDE = grammar_guide(GRAMMAR_CATEGORIES)


# The chat correction keeps the kinds it was tuned with: told about word forms too, it started rewording such mistakes
# into its natural version instead of listing them. A card's check (and the sorting of old mistakes) names them.
CHAT_GRAMMAR_CATEGORIES = [c for c in GRAMMAR_CATEGORIES if c != "word_form"]


CHAT_GRAMMAR_GUIDE = grammar_guide(CHAT_GRAMMAR_CATEGORIES)


# Notes that are not grammar mistakes: correct English that could be said better.
CATEGORIES = [*CHAT_GRAMMAR_CATEGORIES, "word_choice", "collocation", "register", "other"]


VI_TRANSLATION_RULE = (
    "natural spoken Vietnamese that keeps the meaning and tone (not word by word): keep every idea and image of "
    'the English and never swap in a different one; say idioms by what they mean ("Nice catch" = "Tinh mắt '
    'ghê, bắt được lỗi hay đấy"); keep who is who: each person (I, you, he, she, they, a name) stays the same '
    'person, and whoever does or gets something still does or gets it; always call yourself "mình" and the '
    'other person "bạn", without "ạ" (it does not go with mình/bạn); keep technical terms (PR, deploy, bug, '
    "refactor...) in English the way Vietnamese engineers say them, but translate every everyday word, slang "
    "and idiom: an English word left in the Vietnamese explains nothing"
)


# How the Vietnamese should sound for the relationship: a client or a manager is never greeted with "Ê".
VI_REGISTER = {
    "casual": "",
    "professional": (
        '; polite, as to a colleague, a manager or a client: never "Ê" or slang; greet with "Chào" and their name, '
        'or their name and "ơi", or "Bạn ơi"'
    ),
}


# How everyone in the chats talks, in direct messages and in group channels alike.
NATIVE_STYLE_RULE = """\
- Say it the way a native speaker really would. Never use: "That sounds...", "Oh wow", "I understand
  that", "Could you elaborate", "It's great that", "fantastic", "amazing", "absolutely", "certainly",
  "delve", "robust", "crucial", "journey". Don't put an exclamation mark in every sentence.
- Start differently from your last messages, and use an interjection (oh, ugh, haha) only when you feel it:
  it has to fit the news and the person (never a groan to a client or about good news).
- Use an idiom only for what it really means in that situation, never as decoration."""


def vi_rule(register: str = "") -> str:
    return VI_TRANSLATION_RULE + VI_REGISTER.get(register, "")


def practice_line(targets: list[dict]) -> str:
    """A secret goal for the other side: give the learner a natural chance to use phrases they are learning."""
    left = [t["en"] for t in targets if not t.get("used")]
    if not left:
        return ""
    phrases = ", ".join(f'"{en}"' for en in left)
    return (
        f"\nSecret practice goal, never mention it: the learner is learning {phrases}. Steer the chat so that they "
        "have a natural reason to say it themselves (ask about a situation where it fits). Don't say it yourself."
    )


HISTORY_LIMIT = 24


def history_messages(messages: list[dict]) -> list[dict]:
    # Only the recent turns: a long thread would overflow the model's context window.
    return [{"role": m["role"], "content": m["content"]} for m in messages[-HISTORY_LIMIT:]]


# The word classes a [slot] may name; the page explains no others.
SLOT_LABELS = ["danh từ", "động từ", "tính từ", "trạng từ", "thời gian", "số", "tên riêng", "danh động từ"]


# What the model picks for a structure hint: words of the text, each with its word class. The hint itself is built
# here from the text, so it is always the text's own words, in order, with the part to practise left as it is.
BLANKS_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {"words": {"type": "string"}, "class": {"type": "string", "enum": SLOT_LABELS}},
        "required": ["words", "class"],
    },
}


BLANKS_RULE = (
    "two to four content words or names of it, each copied exactly with its word class in Vietnamese ("
    + ", ".join(SLOT_LABELS)
    + '; "số" only for one number). Never a structure word (if, the, a, are, for, by, can, we, it...), never part of '
    "a phrasal verb or set phrase, and never a word of the part to practise"
)

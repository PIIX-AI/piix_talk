"""Translation for the learner: a message into Vietnamese, the Translate tab's dictionary, and explaining a
coworker's message (idioms, slang, abbreviations)."""

import json
from functools import partial

from ..text import contains, content_words, plain, strip_accents
from .lmstudio import LLMError, complete_json
from .rules import VI_TRANSLATION_RULE, vi_rule

TRANSLATE_SCHEMA = {
    "type": "object",
    "properties": {"vi": {"type": "string"}},
    "required": ["vi"],
}


async def translate(model: str, text: str, register: str = "") -> str:
    messages = [
        {
            "role": "system",
            "content": f"Translate the English text into {vi_rule(register)}. Return JSON.",
        },
        {"role": "user", "content": text},
    ]
    data = await complete_json(model, messages, TRANSLATE_SCHEMA, "translate")
    vi = str(data.get("vi", "")).strip()
    if not vi:
        raise LLMError("Model không dịch được, thử lại nhé")
    return vi


DICTIONARY_SCHEMA = {
    "type": "object",
    "properties": {
        "source": {"type": "string", "enum": ["vi", "en"]},
        "translation": {"type": "string"},
        "alternatives": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "style": {"type": "string", "enum": ["casual", "professional"]},
                    "text": {"type": "string"},
                },
                "required": ["style", "text"],
            },
        },
        "phrases": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"en": {"type": "string"}, "vi": {"type": "string"}},
                "required": ["en", "vi"],
            },
        },
    },
    "required": ["source", "translation", "alternatives", "phrases"],
}


DICTIONARY_PROMPT = f"""You translate for a Vietnamese learner of English. Return JSON:
- source: "vi" if the text is mainly Vietnamese (or Vietnamese mixed with English words), "en" if English.
- translation: for "vi", how a native speaker would naturally say it in English (everyday words and
  phrasal verbs, not word-for-word). Keep what the speaker is doing with the words: a request stays a request,
  asking permission stays asking ("xin phép", "cho em hỏi" -> "Can I...?", "Would it be okay if I...?"), an
  apology stays an apology. Words that only soften a request ("giúp mình", "giùm", "nha", "với") are not
  a request for help: "Bạn gửi giúp mình file này nha" -> "Could you send me this file?", not "Could you help me
  send this file?". For "en", the meaning in {VI_TRANSLATION_RULE}.
- alternatives: only for "vi": a casual and a professional English version, when they differ from
  `translation`, each doing the same thing (a question or a request stays one). Professional means what a
  friendly colleague writes on Slack: polite and plain, about as short as the casual one, one sentence or two
  short ones, never stiff or formal (bad: "We regret to inform you that the release has been postponed until
  further notice."; good: "Heads-up: the release is pushed back, we'll share a new date soon."). Empty for
  "en".
- phrases: up to four English expressions from the English side that are worth learning (idioms, phrasal
  verbs, collocations, polite frames like "would it be okay if"), copied exactly from the English text, each
  with its Vietnamese meaning as used here. Leave out easy words, a plain verb with its object, a plain
  comparison ("bigger than I thought"), and tech words Vietnamese engineers already say in English (merge,
  deploy, PR, bug, build, migration). Most messages have one or two.

Example: "Dự án bị trễ deadline vì khách hàng cứ đổi yêu cầu liên tục"
JSON: {
    json.dumps(
        {
            "source": "vi",
            "translation": "The project slipped past the deadline because the client kept changing the requirements.",
            "alternatives": [
                {"style": "casual", "text": "We blew the deadline 'cause the client kept changing what they wanted."},
                {
                    "style": "professional",
                    "text": "The project missed its deadline due to frequent requirement changes.",
                },
            ],
            "phrases": [
                {"en": "slipped past the deadline", "vi": "bị trễ deadline"},
                {"en": "kept changing", "vi": "cứ thay đổi liên tục"},
                {"en": "blew the deadline", "vi": "lỡ mất deadline (thân mật)"},
            ],
        },
        ensure_ascii=False,
    )
}

Example: "Chị ơi cho em xin phép về sớm 30 phút để đón con nha"
JSON: {
    json.dumps(
        {
            "source": "vi",
            "translation": "Hi, would it be okay if I left 30 minutes early today to pick up my kid?",
            "alternatives": [
                {"style": "casual", "text": "Mind if I head out 30 minutes early to pick up my kid?"},
                {"style": "professional", "text": "Could I leave 30 minutes early today to pick up my child?"},
            ],
            "phrases": [
                {"en": "would it be okay if", "vi": "liệu có được không nếu (xin phép lịch sự)"},
                {"en": "pick up my kid", "vi": "đón con"},
                {"en": "head out", "vi": "về, rời đi (thân mật)"},
            ],
        },
        ensure_ascii=False,
    )
}"""


# Tech words Vietnamese engineers already say in English: alone, never a phrase worth a card.
TECH_WORDS = set(
    "api app backend bug build cache commit config database deploy deployment endpoint feature frontend hotfix "
    "issue log logs merge migration pr release repo server sprint staging task test ticket".split()
)


def stiff(professional: str, casual: str) -> bool:
    """A professional version written like a formal letter: joined with a semicolon, or far longer than the
    casual one it is meant to match."""
    return ";" in professional or bool(casual) and len(professional) > 1.4 * len(casual) + 10


def same_words(a: str, b: str) -> bool:
    """Two versions that mostly use the same words: shown together, one of them adds nothing."""
    wa, wb = content_words(plain(a)), content_words(plain(b))
    return bool(wa and wb) and len(wa & wb) / min(len(wa), len(wb)) > 0.8


def worth_learning(en: str, vi: str) -> bool:
    """A phrase to keep: not left untranslated, and not one tech word."""
    words = plain(en).split()
    return strip_accents(vi) != strip_accents(en) and not (len(words) == 1 and words[0] in TECH_WORDS)


def check_dictionary(data: dict, *, text: str) -> None:
    translation = str(data.get("translation", ""))
    if not translation.strip() or len(translation) > 3 * len(text) + 80:
        raise LLMError("Model dịch bị lỗi", retryable=True)


def prefer_relaxed_professional(data: dict) -> None:
    alts = {a.get("style"): str(a.get("text", "")) for a in data.get("alternatives") or [] if isinstance(a, dict)}
    if alts.get("professional") and stiff(alts["professional"], alts.get("casual", "")):
        raise LLMError("Bản trang trọng còn cứng", retryable=True)


async def dictionary(model: str, text: str) -> dict:
    messages = [{"role": "system", "content": DICTIONARY_PROMPT}, {"role": "user", "content": text}]
    data = await complete_json(
        model,
        messages,
        DICTIONARY_SCHEMA,
        "dictionary",
        max_tokens=700,
        check=partial(check_dictionary, text=text),
        prefer=prefer_relaxed_professional,
    )
    source = "en" if data.get("source") == "en" else "vi"
    translation = str(data["translation"]).strip()
    alternatives = []
    if source == "vi":
        for a in data.get("alternatives") or []:
            alt = str(a.get("text", "")).strip() if isinstance(a, dict) else ""
            # A version that mostly repeats the translation (or the other version) adds nothing to learn, and a
            # professional one still stiff after the retry would teach the wrong register.
            if alt and not any(same_words(alt, x) for x in [translation, *(x["text"] for x in alternatives)]):
                alternatives.append({"style": a.get("style", "casual"), "text": alt})
        casual = next((x["text"] for x in alternatives if x["style"] == "casual"), "")
        alternatives = [x for x in alternatives if x["style"] != "professional" or not stiff(x["text"], casual)]
    english = translation + " " + " ".join(a["text"] for a in alternatives) if source == "vi" else text
    # Keep only phrases that really appear in the English, so a card never teaches an invented expression.
    phrases = [
        {"en": str(p.get("en", "")).strip(), "vi": str(p.get("vi", "")).strip()}
        for p in data.get("phrases") or []
        if isinstance(p, dict)
        and str(p.get("vi", "")).strip()
        and contains(english, str(p.get("en", "")).strip())
        and worth_learning(str(p.get("en", "")), str(p.get("vi", "")))
    ][:4]
    return {"source": source, "translation": translation, "alternatives": alternatives, "phrases": phrases}


EXPLAIN_SCHEMA = {
    "type": "object",
    "properties": {
        "gist_vi": {"type": "string"},
        "phrases": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"en": {"type": "string"}, "vi": {"type": "string"}, "note_vi": {"type": "string"}},
                "required": ["en", "vi", "note_vi"],
            },
        },
    },
    "required": ["gist_vi", "phrases"],
}


EXPLAIN_PROMPT = f"""You help a Vietnamese learner of English understand a chat message from a native-speaking
coworker. Return JSON:
- gist_vi: what the message means and the tone behind it, in one or two short sentences in {VI_TRANSLATION_RULE}.
  You may get who wrote it; in a group chat it may be meant for someone else in it, named in the message: say who
  it is for ("Bạn ấy khen ý của Alex...") and call the learner "bạn" only when it is meant for them. Only what
  this message says: never add reasons or advice it does not contain.
- phrases: the parts a learner might not get: idioms, slang, phrasal verbs, chat abbreviations (lmk, tbh, imo),
  set expressions and words used in a special sense. Up to four, copied exactly from the message, each with
  "vi" (its meaning here, in Vietnamese, the same meaning note_vi and gist_vi give it) and "note_vi" (one short
  Vietnamese note on how or when people use it). Leave out plain words anyone learning English knows. Empty if
  there is nothing tricky.

Example message: "Ugh, we totally blew the deadline. Lmk if you want me to loop in Morgan."
JSON: {
    json.dumps(
        {
            "gist_vi": "Bạn ấy than là team đã lỡ deadline rồi, và hỏi bạn có muốn kéo Morgan vào cùng không.",
            "phrases": [
                {
                    "en": "blew the deadline",
                    "vi": "lỡ mất deadline",
                    "note_vi": "Thân mật, hay dùng khi nói chuyện công việc.",
                },
                {"en": "Lmk", "vi": "cho mình biết", "note_vi": "Viết tắt của 'let me know', chỉ dùng khi nhắn tin."},
                {
                    "en": "loop in",
                    "vi": "kéo ai đó vào cuộc trao đổi",
                    "note_vi": "Hay dùng ở công sở, ví dụ cc ai đó vào email.",
                },
            ],
        },
        ensure_ascii=False,
    )
}

Example message: "That new burger joint is kinda overrated, the fries were mid tho"
JSON: {
    json.dumps(
        {
            "gist_vi": "Bạn ấy thấy quán burger mới không ngon như lời khen, khoai tây chiên cũng bình thường thôi.",
            "phrases": [
                {
                    "en": "overrated",
                    "vi": "được khen quá lời, không hay như người ta nói",
                    "note_vi": "Hay dùng để chê nhẹ thứ đang được nhiều người khen.",
                },
                {
                    "en": "mid",
                    "vi": "bình thường, chẳng có gì đặc biệt",
                    "note_vi": "Tiếng lóng của giới trẻ, chỉ dùng khi nói chuyện thân mật.",
                },
            ],
        },
        ensure_ascii=False,
    )
}"""


def check_explain(data: dict) -> None:
    if not str(data.get("gist_vi", "")).strip():
        raise LLMError("Model giải thích bị lỗi", retryable=True)


async def explain_message(model: str, text: str, speaker: str = "") -> dict:
    # Who wrote it, so the gist says who praises or asks whom ("Smart idea, Alex" praises Alex, not the learner).
    said = f"{speaker} wrote: {text}" if speaker else text
    messages = [{"role": "system", "content": EXPLAIN_PROMPT}, {"role": "user", "content": said}]
    data = await complete_json(model, messages, EXPLAIN_SCHEMA, "explain", max_tokens=600, check=check_explain)
    # Keep only phrases that really are in the message, so the page can underline them.
    phrases = [
        {k: str(p.get(k, "")).strip() for k in ("en", "vi", "note_vi")}
        for p in data.get("phrases") or []
        if isinstance(p, dict) and str(p.get("vi", "")).strip() and contains(text, str(p.get("en", "")).strip())
    ][:4]
    return {"gist_vi": str(data["gist_vi"]).strip(), "phrases": phrases}

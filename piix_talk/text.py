"""Plain text helpers shared by the model code, the database and the API: normalising, comparing and lining up
the learner's words. Nothing here calls the model."""

import difflib
import re
import unicodedata


def strings(value):
    """Every string inside parsed JSON."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def looks_broken(*texts: str) -> bool:
    """Check each field on its own: joined together, a fix right after the phrase it fixes looks repeated."""
    return any(looks_broken_one(str(text)) for text in texts)


def looks_broken_one(text: str) -> bool:
    """Spot degenerate output: the same words over and over, a run of one character, or stray CJK."""
    words = re.findall(r"\w+", text.lower())
    repeated = any(
        len(set(words[i : i + 4])) == 1 or words[i : i + 3] == words[i + 3 : i + 6] for i in range(len(words) - 3)
    )
    return repeated or bool(re.search(r"(\S)\1{7}|[\u3040-\u30ff\u4e00-\u9fff]", text))


def looks_vietnamese(text: str) -> bool:
    """The English reply came out in Vietnamese (a place name like Vũng Tàu alone does not count)."""
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and sum(not c.isascii() for c in letters) / len(letters) > 0.1


# Words no finished chat message ends on: a reply that stops on one was cut off mid-sentence ("I spent like three
# hours in a"). Prepositions are left out: "count me in", "what's it for", "come with?" are fine endings.
DANGLING = {"a", "an", "the", "my", "your", "our", "their", "and", "or", "but", "of"}


def cut_off(text: str) -> bool:
    """The message stops right after a word like "a" or "in", with no punctuation or emoji after it."""
    words = re.findall(r"[A-Za-z']+", text)
    return bool(words) and text.rstrip()[-1:].isalpha() and words[-1].lower() in DANGLING


PLACEHOLDER = r"[\[\]<>{}_*#`]|\.\.\."


def stem(word: str) -> str:
    for ending in ("ing", "ed", "es", "s"):
        if len(word) > len(ending) + 2 and word.endswith(ending):
            return word[: -len(ending)]
    return word


def uses_phrase(text: str, phrase: str) -> bool:
    """Whether the learner's text uses a phrase: its words in order, inflected or not ("ran out" counts for
    "run out" only by its other words), with at most three words between them ("push the meeting back")."""
    words = [stem(w) for w in re.findall(r"[a-z']+", text.lower())]
    wanted = [stem(w) for w in re.findall(r"[a-z']+", phrase.lower()) if w not in {"a", "an", "the"}]
    # A small word at the start belongs to the sentence the phrase came from ("of working from home").
    while len(wanted) > 1 and wanted[0] in {"of", "to", "for", "in", "on", "at"}:
        wanted.pop(0)
    if not wanted:
        return False
    for start, word in enumerate(words):
        if word != wanted[0]:
            continue
        i, gap = start, 0
        for target in wanted[1:]:
            i += 1
            while i < len(words) and words[i] != target and gap < 3:
                i, gap = i + 1, gap + 1
            if i >= len(words) or words[i] != target:
                break
        else:
            return True
    return False


SMALL_WORDS = {"a", "an", "the", "of", "to", "for", "in", "on", "at", "and", "i", "we", "you", "it", "is"}


def content_words(text: str) -> set[str]:
    return {stem(w) for w in re.findall(r"[a-z']+", text.lower())} - SMALL_WORDS


def shares_words(text: str, phrase: str) -> bool:
    """Whether a text and a phrase have a meaningful word in common, e.g. a mistake inside a used phrase."""
    return bool(content_words(text) & content_words(phrase))


def tags(text: str, learner: str) -> bool:
    """Whether a message tags the learner (@name)."""
    return bool(learner) and f"@{learner}".lower() in text.lower()


# A [slot] in a pattern or a structure hint.
SLOT = re.compile(r"\[[^\]]*\]")


# A text's parts: a word (with its apostrophes and hyphens) or a punctuation mark.
TOKEN = re.compile(r"[\w'’-]+|[^\w\s]")


def find_words(norm: list[str], words: list[int], want: list[str], taken: set[int]) -> set[int]:
    """The token positions of the first run of the text's words that reads want, none of them taken."""
    for k in range(len(words) - len(want) + 1):
        run = words[k : k + len(want)]
        if [norm[i] for i in run] == want and not taken & set(run):
            return set(range(run[0], run[-1] + 1))
    return set()


# Words that make no expression on their own, even two of them together ("ok thanks").
FILLERS = {"ok", "okay", "thanks", "thank", "yes", "yeah", "hi", "hello", "hey", "lol", "guys", "sure", "cool", "nice"}


def expression(en: str) -> bool:
    """Two or more meaningful lowercase words that are not garbled: an expression, not a name or a filler."""
    words = [w for w in re.findall(r"[A-Za-z']+", en) if w.islower()]
    meaningful = [w for w in words if w not in SMALL_WORDS and w not in FILLERS]
    return len(meaningful) >= 2 and not looks_broken(en) and not en.lstrip().startswith("@")


def related(a: str, b: str) -> bool:
    """Two English texts about the same words: a meaningful word in common, or mostly the same letters (a typo
    fixed, deployement -> deployment)."""
    return shares_words(a, b) or difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() >= 0.6


INFLECTIONS = {"s", "es", "ed", "d", "ing", "er", "est", "'s", "'"}


def spelling_hint(wrong: str, right: str) -> str:
    """Explain a one-word typo letter by letter, or return "" if the fix is more than a typo.

    Small models cannot see letters inside a token, so their own spelling explanations are often wrong.
    """
    # A phrase like "our deployement date" counts when exactly one of its words changed.
    pairs = [(x, y) for x, y in zip(normalize(wrong).split(), normalize(right).split(), strict=False) if x != y]
    if len(pairs) != 1 or len(normalize(wrong).split()) != len(normalize(right).split()):
        return ""
    a, b = pairs[0]
    # Short words (a/an, to/too) differ by meaning, not spelling.
    if len(b) < 4 or not re.fullmatch(r"[a-z']+", a) or not re.fullmatch(r"[a-z']+", b):
        return ""
    short, long = sorted((a, b), key=len)
    if long.startswith(short) and long[len(short) :] in INFLECTIONS:
        return ""  # make -> makes is grammar, not spelling
    if sorted(a) == sorted(b):
        return f"Viết đúng là {b} (đảo thứ tự chữ cái)."
    ops = [op for op in difflib.SequenceMatcher(None, a, b).get_opcodes() if op[0] != "equal"]
    changed = sum(max(i2 - i1, j2 - j1) for _, i1, i2, j1, j2 in ops)
    if not ops or changed > 2 or any(tag == "replace" for tag, *_ in ops):
        return ""
    parts = []
    for tag, i1, i2, j1, j2 in ops:
        letters = a[i1:i2] if tag == "delete" else b[j1:j2]
        where = f" sau {b[:j1]}" if j1 else " ở đầu"
        parts.append(f"{'thừa' if tag == 'delete' else 'thiếu'} chữ {letters}{where}")
    return f"Viết đúng là {b} ({', '.join(parts)})."


# Casual and contracted forms, expanded so that "want to" -> "wanna" compares as no change at all.
CASUAL_FORMS = {
    "wanna": "want to",
    "gonna": "going to",
    "gotta": "got to",
    "kinda": "kind of",
    "yeah": "yes",
    "yep": "yes",
    "okay": "ok",
    "thanks": "thank you",
    "thx": "thank you",
    "lemme": "let me",
    "gimme": "give me",
    "dunno": "do not know",
    "cuz": "because",
    "'cause": "because",
    "pls": "please",
    "can't": "cannot",
    "won't": "will not",
    "n't": " not",
    "'m": " am",
    "'re": " are",
    "'ll": " will",
    "'ve": " have",
    "'d": " would",
}


# After these words "'s" is "is" (or "has"), never the possessive "'s" it is after a noun ("Tom's car"), so "He's
# taller" and "He is taller" compare the same.
IS_SHORT = re.compile(r"\b(he|she|it|that|what|there|here|who|where|how)'s\b")


def plain(text: str) -> str:
    text = IS_SHORT.sub(r"\1 is", normalize(text.replace("’", "'")))
    for short, full in CASUAL_FORMS.items():
        # Whole words match as words; endings like "n't" and "'m" match inside a word.
        text = re.sub(re.escape(short) if "'" in short else rf"\b{short}\b", full, text)
    return " ".join(text.split())


def real_fix(wrong: str, right: str, user_text: str) -> bool:
    """A fix is usable when "wrong" is English the learner really wrote and "right" is different real English,
    not Vietnamese or a placeholder like "[something else]" or "right_placeholder"."""
    key = normalize(wrong)
    return (
        bool(key)
        and key in normalize(user_text)
        and wrong.isascii()
        and right.isascii()
        and not re.search(PLACEHOLDER, right)
        # Nothing or only the style changed (want to -> wanna): correct either way, so not a mistake.
        and plain(wrong) != plain(right)
    )


def strip_accents(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn").lower().strip()


def contains_words(text: str, part: str) -> bool:
    """The part's words appear together in the text (casual and full forms alike)."""
    words, part_words = plain(text).split(), plain(part).split()
    return bool(part_words) and any(
        words[i : i + len(part_words)] == part_words for i in range(len(words) - len(part_words) + 1)
    )


def kept_as_is(natural: str, wrong: str, right: str) -> bool:
    """The natural rewrite contradicts the fix: it keeps the flagged words as they were, and either leaves the fix
    out or the fix only drops words ("on Tuesday" -> "Tuesday", yet "I'll be free on Tuesday" suggested). A fix
    that adds words around them ("address" -> "the address") is kept even though the rewrite holds "address"."""
    if not contains_words(natural, wrong):
        return False
    dropped_only = contains_words(wrong, right)
    return dropped_only or not contains_words(natural, right)


def wrong_length(error: dict) -> int:
    return len(error["wrong"])


def merge_overlapping(errors: list[dict]) -> list[dict]:
    """Two fixes of the same words ("discuss" -> "discussed" and "discuss about" -> "discuss") become one ("discuss
    about" -> "discussed"): shown apart they contradict each other, and putting both in leaves a word wrong."""
    merged: list[dict] = []
    # Longest first; sorted() keeps the message's order among equally long ones, reversed or not.
    for e in sorted(errors, key=wrong_length, reverse=True):
        outer = next((m for m in merged if contains_words(m["wrong"], e["wrong"])), None)
        if outer is None:
            merged.append(dict(e))
        elif contains_words(outer["right"], e["wrong"]):
            outer["right"] = replace_first(outer["right"], e["wrong"], e["right"])
            outer["explain_vi"] = f"{outer['explain_vi']} {e['explain_vi']}".strip()
    # Back in the order of the message. No two merged fixes share their words (the second would have been merged
    # into the first), so each is placed where its words first come up among the errors.
    by_wrong = {m["wrong"]: m for m in merged}
    return [by_wrong.pop(e["wrong"]) for e in errors if e["wrong"] in by_wrong]


def overlaps(a: str, b: str) -> bool:
    a, b = normalize(a), normalize(b)
    return bool(a and b) and (a in b or b in a)


# English words that are also everyday Vietnamese without accents ("hay", "can thiệp"): never blanked in Vietnamese.
VI_LOOKALIKES = set("ban can cho con hay la ma mat may nam no sau ten tim tin".split())


def fix_words(wrong: str, right: str) -> list[str]:
    """The words only the fix has ("went" for "go" -> "went"): what a hint must not say before the learner finds
    the fix."""
    before = set(normalize(wrong).split())
    return [w for w in normalize(right).split() if w not in before and w not in VI_LOOKALIKES]


def without_fix(text: str, wrong: str, right: str) -> str:
    """The text with the fix's own words blanked ("dùng went thay vì go" -> "dùng ___ thay vì go"): asked not to,
    the model still names them now and then, and the learner is about to find them themselves."""
    for w in fix_words(wrong, right):
        text = re.sub(rf"(?<![\w']){re.escape(w)}(?![\w'])", "___", text, flags=re.I)
    return text


def repeats_neighbours(text: str, wrong: str, fix: str) -> bool:
    """The fix brings words the message already has right next to the flagged part ("go" -> "goes to work" in "He
    go to work"), so putting it in would say them twice."""
    i = text.lower().find(wrong.lower())
    if i < 0:
        return False
    before = normalize(text[:i]).split()
    after = normalize(text[i + len(wrong) :]).split()
    words = normalize(fix).split()
    return any(words[-k:] == after[:k] for k in range(1, len(words) + 1) if len(after) >= k) or any(
        words[:k] == before[-k:] for k in range(1, len(words) + 1) if len(before) >= k
    )


def in_order(words: list[str], within: list[str]) -> bool:
    """Every word of words appears in within, in the same order (others may come between)."""
    rest = iter(within)
    return all(w in rest for w in words)


def taken_in(text: str, wrong: str, fix: str, reach: int = 3) -> str:
    """The flagged part widened over the words beside it that the fix writes again. "take care" -> "I'm just taking
    care of" in "I just take care" restates "I just": put in as flagged, the message would read "I just I'm just
    taking care of". Up to reach words on each side are taken when the fix starts (or ends) with them in order,
    casual and full forms alike ("I'm" holds "I")."""
    i = text.lower().find(wrong.lower())
    if i < 0 or not wrong:
        return wrong
    words = plain(fix).split()
    start, end = i, i + len(wrong)
    before = list(re.finditer(r"[\w']+", text[:i]))
    for k in range(min(reach, len(before)), 0, -1):
        side = plain(" ".join(m.group() for m in before[-k:])).split()
        if in_order(side, words[: len(side) + 2]):
            start = before[-k].start()
            break
    after = list(re.finditer(r"[\w']+", text[end:]))
    for k in range(min(reach, len(after)), 0, -1):
        side = plain(" ".join(m.group() for m in after[:k])).split()
        if in_order(side, words[-(len(side) + 2) :]):
            end += after[k - 1].end()
            break
    return text[start:end]


def has_words(text: str) -> bool:
    """False for messages made only of emoji, numbers or punctuation: nothing to correct."""
    return any(c.isalpha() for c in text)


def chat_lines(lines: list[dict]) -> str:
    return "\n".join(f"{line['who']}: {line['text']}" for line in lines) or "(none)"


def similar(a: str, b: str) -> bool:
    """A fix should look like the words it fixes: share a word, or most of the letters (deployement)."""
    shared = set(normalize(a).split()) & set(normalize(b).split())
    return bool(shared) or difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() >= 0.5


def contains(text: str, part: str) -> bool:
    return bool(part) and part.lower() in text.lower()


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def replace_first(text: str, old: str, new: str) -> str:
    """Replace the first occurrence of old, ignoring case."""
    # Spliced in by hand rather than with re.sub, which would read backslashes in `new` as group references.
    found = re.search(re.escape(old), text, flags=re.IGNORECASE)
    return text[: found.start()] + new + text[found.end() :] if found else text


def vietnamese_word(word: str) -> bool:
    """A lowercase word with accents is Vietnamese; capitalised names with accents (Bánh Mì, Bến Thành) are fine."""
    return not word.isascii() and not word[0].isupper()


def english_part(text: str) -> str:
    """The English words of a phrase up to the first Vietnamese one."""
    words = []
    for word in text.split():
        if vietnamese_word(word):
            break
        words.append(word)
    return " ".join(words)


def fixed_message(message: str, wrong: str, answer: str) -> str:
    """The learner's message as they fixed it: their answer when it is the whole message again (it has most of
    the words around the wrong part), else the message with their answer in place of the wrong part."""
    if not contains(message, wrong):
        return answer
    whole = context_kept(message, wrong, answer) >= 0.6 or repeats_neighbours(message, wrong, answer)
    return answer if whole else replace_first(message, wrong, answer)


def context_kept(sentence: str, part: str, answer: str) -> float:
    """How much of the sentence around the part the answer repeats, by words: near 1 when the learner retyped the
    whole sentence, near 0 when they typed only the part (counting words, not length: in a short sentence the
    part is most of it)."""
    around = plain(replace_first(sentence, part, " ")).split()
    typed = set(plain(answer).split())
    return sum(w in typed for w in around) / len(around) if around else 1.0


def corrected_sentence(natural: str, message: str, wrong: str, right: str) -> str:
    """The learner's sentence corrected: the natural rewrite's sentence with the fix if it is all English, else the
    message with the fix put in place of the wrong part."""
    return sentence_with(natural, right) or replace_first(message, wrong, right)


def sentence_with(text: str, part: str) -> str:
    """The first all-English sentence of the text that holds the part, or ""."""
    return next((s for s in sentences(text) if english_with(s, part)), "")


def english_with(sentence: str, part: str) -> bool:
    """An English sentence (no Vietnamese words) that holds the part word for word."""
    return contains(sentence, part) and not any(vietnamese_word(w) for w in re.findall(r"\w+", sentence))


def normalize(text: str) -> str:
    return re.sub(r"[^\w']+", " ", text.lower()).strip()


def looks_whole(sentence: str, part: str, answer: str) -> bool:
    """An answer that is a sentence of its own, not a fix of the part: several words longer than the part and
    most of the sentence's length. Put in place of the part it would make nonsense nobody wrote."""
    words = len(normalize(answer).split())
    return words > len(normalize(part).split()) + 2 and words >= 0.6 * len(normalize(sentence).split())


def widened(sentence: str, part: str, answer: str) -> str:
    """The part with the words next to it that the answer repeats ("I'm agree" for "am agree" in "I am agree
    with you" covers "I am agree"), so putting the answer in never says them twice."""
    i = sentence.lower().find(part.lower())
    if i < 0:
        return part
    start, end = i, i + len(part)
    typed = plain(answer).split()
    before = list(re.finditer(r"\S+", sentence[:i]))
    for k in range(min(3, len(before)), 0, -1):
        words = plain(" ".join(m[0] for m in before[-k:])).split()
        if words and typed[: len(words)] == words and len(words) < len(typed):
            start = before[-k].start()
            break
    after = list(re.finditer(r"\S+", sentence[end:]))
    for k in range(min(3, len(after)), 0, -1):
        words = plain(" ".join(m[0] for m in after[:k])).split()
        if words and typed[-len(words) :] == words and len(words) < len(typed):
            end += after[k - 1].end()
            break
    return sentence[start:end]


def typed_part(sentence: str, part: str, answer: str) -> str:
    """What the learner wrote in place of the part when they retyped the sentence around it: their words lined up
    with the sentence's, the stretch that stands where the part stood ("the logs show" in "the logs show a lot of
    timeout error" for "the logs shows"). Edits elsewhere in the sentence are left out; "" when the part is not
    in the sentence."""
    i = sentence.lower().find(part.lower())
    if i < 0:
        return ""
    ours, theirs = list(re.finditer(r"\S+", sentence)), list(re.finditer(r"\S+", answer))
    first = next(k for k, m in enumerate(ours) if m.end() > i)
    last = next(k for k, m in reversed(list(enumerate(ours))) if m.start() < i + len(part)) + 1
    ops = difflib.SequenceMatcher(
        None, [normalize(m[0]) for m in ours], [normalize(m[0]) for m in theirs], autojunk=False
    ).get_opcodes()
    start = end = None
    lead = trail = ""
    for tag, i1, i2, j1, j2 in ops:
        # An edit that crosses the part's edge belongs to the fix: the stretch widens to take it in. Words of the
        # part before their answer starts (or after it ends) were not typed, not taken out: they stay.
        if start is None and (i1 <= first < i2 or i1 == i2 == first):
            start = j1 + (first - i1 if tag == "equal" else 0)
            if tag == "delete" and j1 == 0:
                lead = " ".join(m[0] for m in ours[first : min(i2, last)])
        if end is None and (i1 < last <= i2 or i1 == i2 == last):
            end = j1 + (last - i1) if tag == "equal" else j2
            if tag == "delete" and j1 == len(theirs):
                trail = " ".join(m[0] for m in ours[max(i1, first) : last])
    if start is None or end is None or end <= start:
        return ""
    return " ".join(x for x in (lead, answer[theirs[start].start() : theirs[end - 1].end()], trail) if x)


def just_the_part(sentence: str, part: str, answer: str) -> bool:
    """The learner typed only the fixed part, not the whole sentence. Words around the part in their answer ("I'm
    so tired today" for "very" in "I am very tire today") mean more than the part: put in, they would say those
    words twice."""
    return (
        contains(sentence, part)
        and context_kept(sentence, part, answer) < 0.5
        and not repeats_neighbours(sentence, part, answer)
    )

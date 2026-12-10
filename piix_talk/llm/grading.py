"""Grading a review answer: the learner's words are put back into the sentence, then the model answers small
questions and the code decides Right, Almost or Not yet."""

from ..text import (
    SLOT,
    contains,
    just_the_part,
    looks_whole,
    normalize,
    plain,
    replace_first,
    typed_part,
    widened,
    without_fix,
)
from .cards import right_and_same_item
from .lmstudio import LLMError, complete_json
from .profiles import profiles

# The grade is split into the questions behind it, answered in this order: what the reference means, what the
# learner's answer means, then whether it is grammatical, says the same thing and sounds natural. The verdict is
# derived from those in code: asked for one label, the model calls an ungrammatical answer ("It depend on") or one
# that changes the meaning ("late for" for "miss") "close" because it is nearly there.
CHECK_SCHEMA = {
    "type": "object",
    "properties": {
        "reference_vi": {"type": "string"},
        "understood_vi": {"type": "string"},
        "differences": {"type": "string"},
        "grammatical": {"type": "boolean"},
        "same_meaning": {"type": "boolean"},
        "natural": {"type": "boolean"},
        "comment_vi": {"type": "string"},
    },
    "required": [
        "reference_vi",
        "understood_vi",
        "differences",
        "grammatical",
        "same_meaning",
        "natural",
        "comment_vi",
    ],
}


CHECK_PROMPT = """You grade a Vietnamese learner's English answer in a flashcard review. Ignore capitalisation and
punctuation. Full and casual forms are the same (thank you / thanks, I am / I'm, going to / gonna). Answer in steps:
- reference_vi: what the reference answer means, in Vietnamese.
- understood_vi: how a native speaker would understand the learner's answer exactly as written, only in Vietnamese
  (no English). If it is correct, a natural translation. If it has mistakes, translate it word for word with them,
  so a wrong tense gives the wrong time and a wrong word the wrong meaning ("I go there yesterday" -> "Tôi đi đến
  đó hôm qua (nhưng động từ ở hiện tại, nghe như việc thường làm)"); if it makes no sense, say what it sounds like.
- differences: in English, each word or phrase the learner used instead of the reference's, with what each one
  means here ("fixed" = repaired it, "ran into" = met it by chance); "none" if they say it the same way.
- grammatical: is the learner's answer correct English? false for any wrong verb or word form, missing or extra
  word, or wrong preposition ("She working", "explain about", "It make sense"). A phrase on its own is fine when
  a phrase was asked for.
- same_meaning: going by differences, does the learner's answer say what the reference says? Same action, same
  time, and who does what to whom ("I'll call you" for "call me" is false). Compare reference_vi with
  understood_vi: if they swap who gives and who gets, who teaches and who learns, or who sends to whom, it is
  false however small the change in words. Other words with the same meaning are
  fine ("call off" for "cancel"), but a word that changes what happened is not ("I solved a problem" for "I ran
  into a problem": fixed it, not met it). For a task to say something in their own words, true when it does what
  the task asks. When fixing a mistake, another tense that fits the sentence just as well is the same meaning (with
  no time word, "I've finished the report" for "I finished the report"); a tense the sentence's time words rule
  out is not.
- natural: could a native speaker say it like this in a chat, casual or formal? false only when it is awkward,
  word for word, or too short, like a label.
- comment_vi: one short Vietnamese sentence. If all three are true, why it works; otherwise what is wrong and a
  hint for fixing it, without writing out the corrected answer (the learner tries again before seeing it)."""


# A second, narrow look at an answer the first pass called right. Asked many questions at once, a small model fills
# in reference_vi and understood_vi that disagree ("gửi nó cho tôi" / "Tôi sẽ gửi nó cho bạn") and still answers
# same_meaning true, or lists a missing article under differences and still calls the answer grammatical. Asked
# only for who the action goes from and to and the one rule that is broken, it notices the rule; the people it
# writes down right ("you -> I" against "I -> you") but still calls the same when asked, so the code compares them.
# Asked for "doer -> receiver" it gave the subject and the object, so "she sent me" and "I got it from her" read as
# swapped; "from -> to" follows what happens. Whether the action itself means the same is left to the first pass:
# asked again, a small model calls any rewording a different action.
SECOND_LOOK_SCHEMA = {
    "type": "object",
    "properties": {
        "reference_flow": {"type": "string"},
        "learner_flow": {"type": "string"},
        "learner_words": {"type": "string"},
        "broken_rule": {"type": "string"},
        "ungrammatical": {"type": "boolean"},
        "comment_vi": {"type": "string"},
    },
    "required": [
        "reference_flow",
        "learner_flow",
        "learner_words",
        "broken_rule",
        "ungrammatical",
        "comment_vi",
    ],
}


SECOND_LOOK_PROMPT = """You double-check a flashcard grade. Another grader said the learner's English answer is
correct and means the same as the reference. Look again, like a strict English teacher marking a test. Follow the
task: when only one part of a sentence is judged, mistakes elsewhere in it do not count.
- reference_flow: in the reference (or the task's Vietnamese), the person the action, thing or words come from
  and the person they go to, as "from -> to" in English; "-" where there is none. It follows what happens, not
  which word is the subject: "she sent me a gift", "I got a gift from her" and "I was given a gift by her" are
  all "she -> me", and "can I use your car?" and "can you lend me your car?" are both "you -> me".
- learner_flow: the same for the learner's answer, exactly as written, even when it goes the other way.
- learner_words: the learner's answer copied word by word, separated by " | ".
- broken_rule: going word by word, the rule of standard English grammar the learner's answer breaks, in a few
  English words ("third person -s", "article before a singular countable noun", "no preposition after this
  verb"), or "none". A missing article, preposition or auxiliary
  breaks a rule. Casual English, contractions and a phrase on its own (when a phrase was asked for) break none.
- ungrammatical: true when broken_rule is not "none".
- comment_vi: one short Vietnamese sentence on what is wrong in the learner's answer, if anything (the wrong
  grammar, or a different person doing or getting the action), and a hint, without writing out the corrected
  answer; empty when nothing is wrong."""


async def second_look(model: str, question: str) -> dict | None:
    """The narrow recheck of an answer the first pass called right, or None when it fails (the grade stands)."""
    messages = [{"role": "system", "content": SECOND_LOOK_PROMPT}, {"role": "user", "content": question}]
    try:
        return await complete_json(model, messages, SECOND_LOOK_SCHEMA, "second_look", temperature=0.1, max_tokens=300)
    except LLMError:
        return None


# A personal pronoun stands for the same person as subject or object ("I" and "me"), so "you -> me" and "you -> I"
# name the same people.
PERSON = {
    "i": "i",
    "me": "i",
    "we": "we",
    "us": "we",
    "you": "you",
    "he": "he",
    "him": "he",
    "she": "she",
    "her": "she",
    "they": "they",
    "them": "they",
}


def people(flow: str) -> list[str | None]:
    """Who an action goes from and to in "from -> to", each as a person when it is a personal pronoun."""
    return [PERSON.get(plain(part)) for part in str(flow).split("->")[:2]]


# The same people in Vietnamese, longest first so "chúng tôi" is "we" and not "tôi". A card's Vietnamese is what
# the learner says, so it names the people as the English answer should.
VI_PERSON = [
    ("chúng tôi", "we"),
    ("chúng ta", "we"),
    ("chúng mình", "we"),
    ("anh ấy", "he"),
    ("ông ấy", "he"),
    ("cô ấy", "she"),
    ("chị ấy", "she"),
    ("bà ấy", "she"),
    ("họ", "they"),
    ("tôi", "i"),
    ("mình", "i"),
    ("tớ", "i"),
    ("bạn", "you"),
]


def persons_in(text: str) -> set[str]:
    """The people a text names with a personal pronoun, English or Vietnamese."""
    words = f" {normalize(text)} "
    found = {PERSON[w] for w in plain(text).split() if w in PERSON}
    for vi, person in VI_PERSON:
        if f" {vi} " in words:
            found.add(person)
            words = words.replace(f" {vi} ", " ")
    return found


def other_people(look: dict, answer: str, source: str) -> bool:
    """Whether the learner's answer has the action going from or to another person than the card's source (its
    reference and its Vietnamese) does. Only pronouns are compared, since other words for the same person ("my boss",
    "the boss") would read as a difference, and only pronouns the texts really have: the model makes up a doer
    for "let me check" ("you") and people for a phrase with no one in it."""
    said, meant = persons_in(answer), persons_in(source)
    ours, theirs = people(look.get("reference_flow", "")), people(look.get("learner_flow", ""))
    return any(a and b and a != b and a in meant and b in said for a, b in zip(ours, theirs, strict=False))


def second_verdict(verdict: str, look: dict | None, answer: str, source: str) -> str:
    """The verdict after the second look: Almost when it finds the action going from or to other people, or a
    broken rule; otherwise the first verdict. It never fails an answer on its own. Both are one look against
    another, and on right answers said another way ("I got an email from her" for "she sent me an email", "can
    you lend me" for "can I borrow") a small model still reads the people the other way round, so the learner is
    told to look again without being marked wrong for it. With no source the people are not compared: in a task
    to say something in their own words ("talk about your deadline") the learner is "I", the task "you"."""
    if not look:
        return verdict
    doubt = look.get("ungrammatical") is True or bool(source) and other_people(look, answer, source)
    return "close" if doubt else verdict


def result(verdict: str, comment: str, by: str, understood: str = "") -> dict:
    """A verdict on the learner's answer, and what decided it: a rule, an exact match or the model."""
    return {"verdict": verdict, "comment_vi": comment, "understood_vi": understood, "by": by}


def check_grading(data: dict) -> None:
    comment = str(data.get("comment_vi", ""))
    if not comment.strip() or len(comment) > 300 or len(str(data.get("understood_vi", ""))) > 300:
        raise LLMError("Model chấm bài bị lỗi", retryable=True)


async def check_answer(
    model: str,
    kind: str,
    prompt: str,
    expected: str,
    answer: str,
    sentence: str = "",
    fixed: str = "",
    rule: str = "",
    also: tuple[str, ...] = (),
) -> dict:
    # A pattern card (its answer has [slots]) asks for the learner's own sentence; the pattern is only a hint.
    pattern = kind == "phrase" and bool(SLOT.search(expected))
    if pattern and SLOT.search(answer):
        return result("wrong", "Điền vào chỗ trống [...] bằng ý của bạn.", "rule")
    # For a mistake the learner may retype just the fixed part or the whole fixed sentence; other fixes the card
    # lists are right too, alone or in the sentence. Full and casual forms (thank you / thanks) are the same.
    answers = [] if pattern else [expected, fixed]
    others = [*also, *(replace_first(sentence, prompt, a) for a in also if sentence)]
    if plain(answer) in {plain(a) for a in answers} - {""}:
        if normalize(answer) in {normalize(a) for a in answers}:
            return result("correct", "Khớp đáp án.", "exact")
        return result("correct", "Chỉ khác dạng đầy đủ và dạng thân mật.", "form")
    if plain(answer) in {plain(a) for a in others}:
        return result("correct", "Đây cũng là một cách nói đúng.", "also")
    reference, said = expected, answer
    if pattern:
        task = (
            f'Say one English sentence: "{prompt}". The suggested pattern "{expected}" is optional: they may fill '
            "its [slots] with their own words or say it another way. Copying the pattern with its [slots] is not an "
            "answer."
        )
    elif kind == "phrase":
        task = f'Say the Vietnamese "{prompt}" in natural English.'
    elif sentence:
        task = (
            f'In the sentence "{sentence}", fix the wrong part "{prompt}", keeping the sentence\'s meaning. Only '
            "that part is judged: mistakes elsewhere that were already in the sentence do not count against them, "
            "nor does a word they wrote another correct way."
        )
        reference = fixed or expected
        # Just the fixed part, put back into the sentence, is what they said: judged alone, a short fix looks
        # incomplete ("talked about": "no subject") or wrong ("I relied" for "I relied on him"). It goes into the
        # fixed sentence when there is one, so a mistake elsewhere that the card does not teach is not judged.
        # Retyped with the sentence around it: only what stands in the part's place is put in, so a mistake
        # elsewhere that they left as it was (or a word around it they changed) is not judged.
        base, part = (fixed, expected) if contains(fixed, expected) else (sentence, prompt)
        alone = just_the_part(sentence, prompt, answer)
        if alone and not looks_whole(sentence, prompt, answer):
            said = replace_first(base, widened(base, part, answer), answer)
        elif contains(sentence, prompt) and not alone:
            own = typed_part(sentence, prompt, answer)
            if own:
                said = replace_first(base, widened(base, part, own), own)
    else:
        task = f'Correct the mistake in the English "{prompt}".'
    if rule:
        task += f" Why the original was wrong: {rule}"
    question = f"Task: {task}\nReference answer: {reference}\nLearner's answer: {said}"
    messages = [{"role": "system", "content": CHECK_PROMPT}, {"role": "user", "content": question}]
    data = await complete_json(model, messages, CHECK_SCHEMA, "check", max_tokens=400, check=check_grading)
    comment = str(data.get("comment_vi", "")).strip()
    if right_and_same_item(data):
        verdict = "correct" if data.get("natural") is True else "close"
        look = await second_look(model, question) if profiles.of(model).second_look else None
        source = "" if pattern else f"{reference} {prompt if kind == 'phrase' else fixed}"
        checked = second_verdict(verdict, look, said, source)
        if checked != verdict:
            verdict = checked
            comment = str(look.get("comment_vi", "")).strip() or comment
    else:
        verdict = "wrong"
    if verdict != "correct":
        # The learner tries again before seeing the answer: the comment must not hand it to them (the words they
        # wrote themselves are theirs to read).
        comment = without_fix(comment, f"{prompt if kind == 'mistake' else ''} {answer}", expected)
    return result(verdict, comment, "model", str(data.get("understood_vi", "")).strip())

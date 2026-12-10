"""The pure text helpers behind corrections and grading. They run without a model, so they are pinned here."""

import pytest

from piix_talk import llm, text
from piix_talk.llm.correction import reread_fix
from piix_talk.llm.grading import persons_in
from piix_talk.llm.replies import before_question


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Hello,  World! It's OK", "hello world it's ok"),
        ("", ""),
    ],
)
def test_normalize(raw, expected):
    assert text.normalize(raw) == expected


def test_plain_expands_casual_forms():
    assert text.plain("I'm gonna go, don't worry") == "i am going to go do not worry"


def test_contains_words_matches_casual_and_full_forms():
    assert text.contains_words("I'm going home now", "I am going")
    assert not text.contains_words("I'm going home now", "we are going")


def test_without_fix_blanks_only_the_fix_words():
    assert text.without_fix("dùng went thay vì go", "go", "went") == "dùng ___ thay vì go"


def test_replace_first_ignores_case_and_replaces_once():
    assert text.replace_first("I GO home and go out", "go", "went") == "I went home and go out"


def test_typed_part_lines_up_a_retyped_sentence():
    sentence = "the logs shows a lot of timeout error"
    assert text.typed_part(sentence, "the logs shows", "the logs show a lot of timeout errors") == "the logs show"
    assert text.typed_part(sentence, "not there", "anything") == ""


def test_widened_takes_in_repeated_neighbours():
    assert text.widened("I am agree with you", "am agree", "I'm agree") == "I am agree"


def test_just_the_part():
    assert text.just_the_part("I am very tire today", "tire", "tired")
    assert not text.just_the_part("I am very tire today", "very", "I'm so tired today")


@pytest.mark.parametrize(
    ("answer", "expected"),
    [("went", "I went to school"), ("I went to school", "I went to school")],
)
def test_fixed_message(answer, expected):
    assert text.fixed_message("I go to school", "go", answer) == expected


def test_real_fix_rejects_style_only_changes():
    assert text.real_fix("go", "went", "I go to school")
    assert not text.real_fix("want to", "wanna", "I want to go")
    assert not text.real_fix("go", "went", "nothing flagged here")


def test_looks_vietnamese():
    assert text.looks_vietnamese("Mình đi Vũng Tàu nhé")
    assert not text.looks_vietnamese("See you at the office")


def test_cut_off():
    assert text.cut_off("I spent like three hours in a")
    assert not text.cut_off("count me in")


def test_looks_broken():
    assert text.looks_broken("ok ok ok ok fine")
    assert not text.looks_broken("That sounds great, see you then.")


def test_english_part_stops_at_vietnamese():
    assert text.english_part("push back hoãn lại") == "push back"


def test_sentences():
    assert text.sentences("Hi there. How are you? Fine!") == ["Hi there.", "How are you?", "Fine!"]


def test_parse_json_finds_json_in_prose():
    assert llm.parse_json('<think>x</think>Sure: {"a": 1} done') == {"a": 1}
    with pytest.raises(llm.LLMError):
        llm.parse_json("no json here")


def test_strip_accents():
    assert text.strip_accents("Đường phố Hà Nội") == "duong pho ha noi"


def test_uses_phrase_matches_inflected_split_phrases():
    assert text.uses_phrase("We pushed it back to Friday", "push back")


def test_content_words_drops_small_words():
    assert text.content_words("I think the release is on Friday") == {"release", "think", "friday"}


def test_spelling_hint():
    assert text.spelling_hint("deployement", "deployment") == "Viết đúng là deployment (thừa chữ e sau deploy)."


def test_replace_first_keeps_backslashes_and_misses_cleanly():
    assert text.replace_first("path is a", "a", r"C:\new") == r"pC:\newth is a"
    assert text.replace_first("nothing here", "zzz", "x") == "nothing here"
    assert text.replace_first("abc", "", "-") == "-abc"


def test_merge_overlapping_joins_fixes_of_the_same_words_in_message_order():
    errors = [
        {"wrong": "yesterday I go", "right": "yesterday I went", "explain_vi": "a"},
        {"wrong": "discuss", "right": "discussed", "explain_vi": "b"},
        {"wrong": "discuss about", "right": "discuss", "explain_vi": "c"},
    ]
    merged = text.merge_overlapping(errors)
    assert [m["wrong"] for m in merged] == ["yesterday I go", "discuss about"]
    assert merged[1]["right"] == "discussed"


def test_before_question_keeps_the_sentences_before_it():
    assert before_question("Nice work. Shipped already. Did it pass?") == "Nice work. Shipped already."
    assert before_question("Did it pass? Great.") == ""


def leftover(original: str, full_fix: str) -> dict:
    return {"original": original, "verdict": "ungrammatical", "full_fix": full_fix, "category": "grammar"}


def test_reread_adds_a_mistake_the_correction_missed():
    text = "When she will arrive, we start the party"
    errors = [{"wrong": "will arrive", "right": "arrives"}]
    fix, replaced = reread_fix(leftover("we start", "we'll start"), text, errors)
    assert (fix["wrong"], fix["right"], replaced) == ("we start", "we'll start", [])


def test_reread_widens_a_fix_that_left_its_words_wrong():
    text = "She gave me an useful advices"
    errors = [{"wrong": "advices", "right": "advice"}]
    fix, replaced = reread_fix(leftover("an useful advice", "useful advice"), text, errors)
    assert (fix["wrong"], fix["right"], replaced) == ("an useful advices", "useful advice", errors)


def test_reread_completes_a_fix_from_inside():
    text = "Yesterday they enter into the room"
    errors = [{"wrong": "enter into", "right": "enter"}]
    fix, replaced = reread_fix(leftover("enter", "entered"), text, errors)
    assert (fix["wrong"], fix["right"], replaced) == ("enter into", "entered", errors)


def test_reread_ignores_words_the_learner_did_not_write():
    errors = [{"wrong": "go", "right": "goes"}]
    assert reread_fix(leftover("she run", "she runs"), "He go home", errors) == (None, [])
    assert reread_fix({**leftover("He goes", "He goes"), "verdict": "ungrammatical"}, "He go", errors) == (None, [])


@pytest.mark.parametrize(
    ("short", "full"),
    [("He's taller than me", "he is taller than me"), ("That’s fine", "that is fine"), ("Tom's car", "tom's car")],
)
def test_plain_reads_is_after_a_pronoun_but_keeps_the_possessive(short, full):
    assert text.plain(short) == full


def test_persons_in_reads_english_and_vietnamese_pronouns():
    assert persons_in("gửi nó cho tôi nhé") == {"i"}
    assert persons_in("chúng tôi gặp họ") == {"we", "they"}
    assert persons_in("Can you send it to me?") == {"you", "i"}


@pytest.mark.parametrize(
    ("message", "wrong", "fix", "widened"),
    [
        ("So I just watch a movie at home", "watch a movie", "I'm just watching a movie", "I just watch a movie"),
        ("When it rains, we stay in", "stay", "we'll stay", "we stay"),
        ("He go to work by bus", "go", "goes to work", "go to work"),
        ("She want to leave early", "want", "wants", "want"),
    ],
)
def test_a_fix_takes_in_the_words_beside_it_that_it_writes_again(message, wrong, fix, widened):
    assert text.taken_in(message, wrong, fix) == widened


def test_a_grammar_mistake_is_the_main_point_over_a_note_on_wording():
    message = "Last weekend I go to the beach and we eat a lot of seafood."
    raw = {
        "natural": "Last weekend I went to the beach and we ate a ton of seafood.",
        "errors": [
            {"category": "past", "wrong": "I go", "right": "I went", "explain_vi": "Quá khứ."},
            {"category": "past", "wrong": "we eat", "right": "we ate", "explain_vi": "Quá khứ."},
        ],
        "note": {
            "has_issue": True,
            "category": "word_choice",
            "wrong": "a lot of seafood",
            "right": "a ton of seafood",
            "explain_vi": "Thân mật hơn.",
        },
    }
    fb = llm.clean_feedback(raw, message)
    assert (fb["note"]["wrong"], fb["note"]["right"]) == ("I go", "I went")
    assert [e["main"] for e in fb["errors"]] == [True, False]

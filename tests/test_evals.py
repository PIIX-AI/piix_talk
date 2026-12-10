"""The rules that keep the accuracy measurement honest."""

from piix_talk.evals import runner as evaluate
from piix_talk.evals.cases import SPLITS


def test_no_eval_sentence_leaks_into_a_prompt():
    assert evaluate.leaked_cases() == []


def test_leak_check_sees_the_prompts(monkeypatch):
    # A check that finds no prompts would pass for the wrong reason.
    assert evaluate.prompt_text().count(" ") > 1000


def test_splits_have_three_groups():
    for name, groups in SPLITS.items():
        assert len(groups) == 3, name
        assert all(groups), name

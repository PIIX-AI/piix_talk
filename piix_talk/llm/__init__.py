"""Everything that talks to the model: prompts, JSON schemas, model calls and the clean-up of what comes back.

The rest of the app uses only the names below. Each submodule covers one job (see its docstring), and
`lmstudio.complete_json` is the one way any of them calls the model.
"""

from .cards import classify_mistakes, prepare_card, vet_phrase
from .coach import mistake_guide, suggest_replies
from .conversation import nudge, opening, turn
from .correction import clean_feedback, correction, grade
from .examples import card_examples
from .grading import check_answer
from .group import group_opening
from .lmstudio import (
    BACKGROUND,
    DEFAULT_MODEL,
    TESTED,
    TESTED_IDS,
    LLMError,
    close,
    default_model,
    download,
    download_status,
    list_models,
    parse_json,
    selected_variants,
    server_url,
    use_server,
)
from .patterns import sentence_pattern
from .profiles import profiles
from .rules import GRAMMAR_CATEGORIES
from .translation import dictionary, explain_message, translate

__all__ = [
    "BACKGROUND",
    "DEFAULT_MODEL",
    "GRAMMAR_CATEGORIES",
    "LLMError",
    "TESTED",
    "TESTED_IDS",
    "card_examples",
    "check_answer",
    "classify_mistakes",
    "clean_feedback",
    "close",
    "correction",
    "default_model",
    "dictionary",
    "download",
    "download_status",
    "selected_variants",
    "explain_message",
    "grade",
    "group_opening",
    "list_models",
    "mistake_guide",
    "nudge",
    "opening",
    "parse_json",
    "prepare_card",
    "profiles",
    "sentence_pattern",
    "server_url",
    "suggest_replies",
    "translate",
    "turn",
    "use_server",
    "vet_phrase",
]

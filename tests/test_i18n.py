"""The English interface: every Vietnamese text the page shows has an English entry in static/i18n/en.json."""

import html as html_text
import json
import re
import unicodedata
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from piix_talk import llm, progress
from piix_talk.app import app

STATIC = Path(__file__).resolve().parent.parent / "piix_talk" / "static"
EN = json.loads((STATIC / "i18n" / "en.json").read_text(encoding="utf-8"))
# A line the page shows as it is in both languages (Vietnamese sentences to try translating, the switch's own label).
AS_IS = "i18n: as is"


def vietnamese(text: str) -> bool:
    return "đ" in text.lower() or any(unicodedata.normalize("NFD", c) != c for c in text)


# Where a "/" starts a regular expression rather than a division: after one of these, or at the start.
REGEX_AFTER = set("(,=:[!&|?{};")
REGEX = re.compile(r"/(?:[^/\\\n\[]|\\.|\[(?:[^\]\\]|\\.)*\])+/[a-z]*")


def js_strings(source: str) -> list[tuple[str, int]]:
    """The quoted strings of a JavaScript file with their line. Comments and regular expressions are skipped, and
    so is a template's own text (markup, or a branch for Vietnamese only); the strings in its ${...} are found."""
    found, i, last = [], 0, "("
    # One entry per open template: 0 while in its text, else how deep in braces its ${...} is.
    templates: list[int] = []
    while i < len(source):
        c = source[i]
        if templates and templates[-1] == 0:
            if c == "\\":
                i += 2
                continue
            if c == "`":
                templates.pop()
                last = "`"
            elif source.startswith("${", i):
                templates[-1] = 1
                last = "{"
                i += 1
            i += 1
            continue
        if source.startswith("//", i):
            i = source.find("\n", i)
            continue
        if source.startswith("/*", i):
            i = source.find("*/", i) + 2
            continue
        if c == "/" and last in REGEX_AFTER and (m := REGEX.match(source, i)):
            i = m.end()
            last = "/"
            continue
        if c in "\"'":
            j = i + 1
            while source[j] != c:
                j += 2 if source[j] == "\\" else 1
            found.append((source[i + 1 : j], source.count("\n", 0, i) + 1))
            i = j + 1
            last = c
            continue
        if c == "`":
            templates.append(0)
        elif templates and c == "{":
            templates[-1] += 1
        elif templates and c == "}":
            templates[-1] -= 1
        if not c.isspace():
            last = c
        i += 1
    return found


def ui_keys() -> set[str]:
    keys = set()
    for path in sorted((STATIC / "js").glob("*.js")):
        source = path.read_text(encoding="utf-8")
        lines = source.splitlines()
        for text, line in js_strings(source):
            if vietnamese(text) and AS_IS not in lines[line - 1]:
                keys.add(text)
        # Keys with no accents (Nghe, Nay, B) are found as t()'s first argument.
        keys.update(re.findall(r'\bt\(\s*"([^"]+)"', source))
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    # The page reads text as the browser decodes it (&amp; is "&"), so the keys are compared decoded too.
    keys.update(html_text.unescape(m.strip()) for m in re.findall(r">([^<>]+)<", html) if vietnamese(m))
    attributes = re.findall(r'(?:title|aria-label|placeholder)="([^"]+)"', html)
    keys.update(html_text.unescape(m) for m in attributes if vietnamese(m))
    return keys


def test_the_page_finds_the_strings_it_shows():
    keys = ui_keys()
    assert {"Ôn bài", "Gợi ý trả lời", "Nghe", "Chia động từ theo chủ ngữ", "Tin nhắn trực tiếp"} <= keys
    assert "Mình chưa hiểu ý bạn lắm" not in keys


def test_every_interface_text_has_english():
    missing = sorted(k for k in ui_keys() if k not in EN)
    assert not missing, missing


def test_what_the_server_names_has_english():
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        meta = client.get("/api/meta").json()
    labels = {*meta["registers"].values()}
    for person in meta["people"].values():
        labels |= {person["role"], *person["topics"]}
    for channel in meta["channels"].values():
        labels |= set(channel["topics"])
    labels |= {title for _, _, title, _ in progress.ACHIEVEMENTS}
    labels |= {m.note_vi for m in llm.TESTED}
    missing = sorted(x for x in labels if vietnamese(x) and x not in EN)
    assert not missing, missing


def test_server_messages_written_whole_have_english():
    api = Path(__file__).resolve().parent.parent / "piix_talk" / "api"
    messages = set()
    for path in api.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        messages |= set(re.findall(r'HTTPException\(\d+, "([^"]+)"\)', source))
        messages |= set(re.findall(r'"note": "([^"]+)"', source))
    assert messages
    assert not sorted(m for m in messages if m not in EN)


@pytest.mark.parametrize("key", sorted(EN))
def test_a_translation_keeps_its_placeholders(key):
    names = set(re.findall(r"\{(\w+)\}", key))
    value = EN[key]
    if isinstance(value, dict):
        assert set(value) == {"one", "other"}
        assert set(re.findall(r"\{(\w+)\}", value["other"])) == names
        assert set(re.findall(r"\{(\w+)\}", value["one"])) <= names
    else:
        assert isinstance(value, str) and value
        assert set(re.findall(r"\{(\w+)\}", value)) == names

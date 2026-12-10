"""Model calls against a fake LM Studio: retries, broken output and errors, without a real model."""

import asyncio
import json
from functools import partial

import httpx
import pytest

from piix_talk import llm
from piix_talk.llm import lmstudio
from piix_talk.llm.profiles import Profiles


class FakeServer:
    """A stand-in for LM Studio: answers each chat completion with the next content, and records what was asked."""

    def __init__(self, *contents: str, status: int = 200, finish: str = "stop"):
        self.asked: list[dict] = []
        self.replies = iter(contents)
        self.status = status
        self.finish = finish

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(json.loads(request.content))
        if self.status != 200:
            return httpx.Response(self.status, text="model not loaded")
        body = {"choices": [{"message": {"content": next(self.replies)}, "finish_reason": self.finish}]}
        return httpx.Response(200, json=body)


@pytest.fixture
def serve(monkeypatch):
    """Route model calls to a FakeServer: `serve(FakeServer(...))`."""
    yield partial(install, monkeypatch)
    asyncio.run(lmstudio.close())


def install(monkeypatch, server: FakeServer) -> FakeServer:
    monkeypatch.setattr(lmstudio.connection, "http", httpx.AsyncClient(transport=httpx.MockTransport(server)))
    return server


def reply_required(data: dict) -> None:
    if not data["reply"]:
        raise llm.LLMError("empty", retryable=True)


def always_retry(data: dict) -> None:
    raise llm.LLMError("try another", retryable=True)


def call(**kwargs):
    messages = [{"role": "user", "content": "hi"}]
    return asyncio.run(lmstudio.complete_json("m", messages, {"type": "object"}, "test", **kwargs))


def test_returns_the_parsed_json(serve):
    asked = serve(FakeServer('{"reply": "Sure"}')).asked
    assert call() == {"reply": "Sure"}
    assert asked[0]["response_format"]["json_schema"]["name"] == "test"
    assert asked[0]["reasoning_effort"] == "none"


def test_broken_output_is_retried_hotter(serve):
    asked = serve(FakeServer('{"reply": "ok ok ok ok ok"}', '{"reply": "Fine"}')).asked
    assert call() == {"reply": "Fine"}
    assert asked[1]["temperature"] > asked[0]["temperature"]


def test_check_failure_after_the_retry_raises(serve):
    serve(FakeServer('{"reply": ""}', '{"reply": ""}'))
    with pytest.raises(llm.LLMError):
        call(check=reply_required)


def test_prefer_only_asks_once(serve):
    asked = serve(FakeServer('{"reply": "a"}', '{"reply": "b"}')).asked
    assert call(prefer=always_retry) == {"reply": "b"}
    assert len(asked) == 2


def test_server_error_is_not_retried(serve):
    asked = serve(FakeServer(status=500)).asked
    with pytest.raises(llm.LLMError, match="500"):
        call()
    assert len(asked) == 1


def test_cut_off_answer_is_retried(serve):
    asked = serve(FakeServer('{"reply": "a"}', '{"reply": "b"}', finish="length")).asked
    with pytest.raises(llm.LLMError):
        call()
    assert len(asked) == 2


def test_connection_address_changes_and_falls_back():
    conn = lmstudio.Connection("http://127.0.0.1:1234/v1")
    conn.use(" http://127.0.0.1:1235/v1/ ")
    assert conn.url == "http://127.0.0.1:1235/v1"
    conn.use("")
    assert conn.url == lmstudio.LMSTUDIO_URL


@pytest.fixture
def looks_again(monkeypatch):
    """Grade with the second look on, whatever the default profile says."""
    monkeypatch.setattr(llm.profiles, "forced", {"second_look": True})


FIRST_PASS = json.dumps(
    {
        "reference_vi": "gửi nó cho tôi",
        "understood_vi": "tôi sẽ gửi nó cho bạn",
        "differences": "none",
        "grammatical": True,
        "same_meaning": True,
        "natural": True,
        "comment_vi": "Tự nhiên.",
    }
)


def second_look(reference: str, learner: str, ungrammatical: bool = False) -> str:
    rule = "some rule" if ungrammatical else "none"
    comment = "Còn sai." if ungrammatical or reference != learner else ""
    return json.dumps(
        {
            "reference_flow": reference,
            "learner_flow": learner,
            "learner_words": "",
            "broken_rule": rule,
            "ungrammatical": ungrammatical,
            "comment_vi": comment,
        }
    )


def grade(answer: str) -> dict:
    return asyncio.run(llm.check_answer("m", "phrase", "gửi nó cho tôi nhé", "send it over", answer))


def test_second_look_doubts_swapped_people(serve, looks_again):
    serve(FakeServer(FIRST_PASS, second_look("you -> I", "I -> you")))
    result = grade("I will send it to you")
    assert (result["verdict"], result["comment_vi"]) == ("close", "Còn sai.")


def test_second_look_ignores_people_the_answer_does_not_have(serve, looks_again):
    serve(FakeServer(FIRST_PASS, second_look("you -> I", "I -> you")))
    assert grade("not my thing")["verdict"] == "correct"


def test_a_broken_rule_only_the_model_sees_makes_it_close(serve, looks_again):
    serve(FakeServer(FIRST_PASS, second_look("you -> me", "you -> me", ungrammatical=True)))
    result = grade("send it to me")
    assert (result["verdict"], result["comment_vi"]) == ("close", "Còn sai.")


def test_failed_second_look_keeps_the_first_grade(serve, looks_again):
    serve(FakeServer(FIRST_PASS, "not json", "still not json"))
    assert grade("send it over to me")["verdict"] == "correct"


def test_unmeasured_model_gets_the_default_and_force_overrides():
    checks = Profiles()
    assert (checks.of("someone/new-model").reread, checks.of("someone/new-model").second_look) == (False, False)
    checks.force(second_look=True)
    assert checks.of("someone/new-model").second_look is True


def test_second_look_ignores_a_doer_the_reference_does_not_name(serve, looks_again):
    serve(FakeServer(FIRST_PASS, second_look("you -> I", "I -> you")))
    result = asyncio.run(llm.check_answer("m", "phrase", "để tôi xem đã", "let me check", "let me have a look"))
    assert result["verdict"] == "correct"


def test_own_words_task_does_not_compare_people(serve, looks_again):
    serve(FakeServer(FIRST_PASS, second_look("you -> -", "I -> -")))
    task = ("phrase", "Nói về sở thích của bạn", "I like [hobby].", "I like painting")
    assert asyncio.run(llm.check_answer("m", *task))["verdict"] == "correct"


def test_server_errors_read_as_one_line():
    page = "<!DOCTYPE html><html><head><title>Error</title></head><body><pre>Internal Server Error</pre></body></html>"
    assert lmstudio.server_error(500, page, "m") == "LM Studio báo lỗi 500: Internal Server Error"
    full = json.dumps({"error": {"message": "Model loading was stopped due to insufficient system resources."}})
    assert lmstudio.server_error(400, full, "big/model").startswith("LM Studio không đủ RAM để load big/model.")
    assert lmstudio.server_error(404, '{"error": {"message": "No such model"}}', "m") == (
        "LM Studio báo lỗi 404: No such model"
    )


async def foreground_then_background() -> list[str]:
    road = lmstudio.Traffic()
    order: list[str] = []
    async with road.turn():
        waiting = asyncio.create_task(background_call(road, order))
        await asyncio.sleep(0.01)
        order.append("foreground done")
    await waiting
    return order


async def background_call(road, order: list[str]) -> None:
    lmstudio.BACKGROUND.set(True)
    async with road.turn():
        order.append("background ran")


def test_a_background_call_waits_for_the_learners_call():
    assert asyncio.run(foreground_then_background()) == ["foreground done", "background ran"]

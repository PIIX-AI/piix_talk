"""The connection to LM Studio's OpenAI-compatible server: one shared HTTP client, model listing, and JSON calls
with a schema, retried when the output is unusable."""

import asyncio
import json
import re
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass

import httpx

from ..config import LMSTUDIO_URL
from ..text import looks_broken, strings

TIMEOUT = httpx.Timeout(300.0, connect=5.0)


class LLMError(Exception):
    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


# Set in a task whose calls nobody is waiting on (checking saved cards, a coworker's unprompted message).
BACKGROUND: ContextVar[bool] = ContextVar("background", default=False)


class Traffic:
    """Calls the learner waits on go first. A local model shares its speed between the calls it runs at once, so
    a card being checked in the background makes the reply to a chat message take twice as long. A background call
    waits until no foreground call is running; one already running finishes."""

    def __init__(self) -> None:
        self.running = 0
        self.quiet = asyncio.Event()
        self.quiet.set()

    @asynccontextmanager
    async def turn(self):
        if BACKGROUND.get():
            await self.quiet.wait()
            yield
            return
        self.running += 1
        self.quiet.clear()
        try:
            yield
        finally:
            self.running -= 1
            if not self.running:
                self.quiet.set()


traffic = Traffic()


class Connection:
    """Where LM Studio is, and one HTTP client for every call to it, so its connections are reused. The address
    starts from LMSTUDIO_URL (the environment or .env) and changes when the learner sets another one in the app."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.http: httpx.AsyncClient | None = None

    def use(self, url: str) -> None:
        self.url = url.strip().rstrip("/") or LMSTUDIO_URL

    def client(self) -> httpx.AsyncClient:
        if self.http is None:
            self.http = httpx.AsyncClient(timeout=TIMEOUT)
        return self.http

    async def close(self) -> None:
        if self.http is not None:
            await self.http.aclose()
            self.http = None


connection = Connection(LMSTUDIO_URL)


def server_url() -> str:
    return connection.url


def use_server(url: str) -> None:
    """Talk to LM Studio at this address from now on; "" goes back to LMSTUDIO_URL."""
    connection.use(url)


async def close() -> None:
    await connection.close()


# The most accurate model in `piix-talk-eval` (see the README), used until another one is picked.
@dataclass(frozen=True)
class TestedModel:
    id: str
    size_gb: float
    note_vi: str
    # The build that was measured, when LM Studio keeps several under one id ("6bit" of google/gemma-4-12b): the
    # others score differently, and LM Studio serves whichever is selected in it.
    variant: str = ""


# The models the app is measured with (README, piix-talk-eval), and the only ones the learner can choose: an
# unmeasured model can grade answers wrong without anyone knowing. The first is the default: on a 16-24 GB machine
# it is the fastest; the 12B one at 6 bits corrects chat almost as well as the 26B one, at half E4B's speed.
TESTED = [
    TestedModel("google/gemma-4-e4b", 6.9, "Nhẹ và nhanh nhất, hợp máy 16 GB RAM trở lên."),
    TestedModel("google/gemma-4-12b", 9.8, "Cân bằng: sửa câu gần bằng 26B, chậm hơn E4B. Hợp máy 24 GB RAM.", "6bit"),
    TestedModel("google/gemma-4-26b-a4b-qat", 15.6, "Chính xác nhất, cần máy 32 GB RAM trở lên."),
]
TESTED_IDS = [m.id for m in TESTED]
DEFAULT_MODEL = TESTED_IDS[0]


def default_model(available: list[str]) -> str:
    """The first tested model LM Studio has, or "" when it has none of them."""
    return next((m for m in TESTED_IDS if m in available), "")


def native_url(path: str) -> str:
    """A path on LM Studio's own API, which sits next to the OpenAI-compatible /v1 one."""
    return f"{connection.url.removesuffix('/v1')}{path}"


async def native(method: str, path: str, **kwargs) -> dict:
    try:
        res = await connection.client().request(method, native_url(path), timeout=30.0, **kwargs)
    except httpx.HTTPError as exc:
        raise LLMError(f"Không kết nối được LM Studio ở {connection.url}") from exc
    if res.status_code >= 400:
        raise LLMError(server_error(res.status_code, res.text, kwargs.get("json", {}).get("model", "")))
    return res.json()


async def download(model: str, variant: str = "") -> dict:
    """Ask LM Studio to download a model, in the given build if there is one to pick: a job to follow, or
    {"status": "already_downloaded"}."""
    return await native(
        "POST", "/api/v1/models/download", json={"model": model, **({"quantization": variant} if variant else {})}
    )


async def selected_variants() -> dict[str, str]:
    """The build LM Studio serves for each model id it has several of ("4bit" for google/gemma-4-12b@4bit). Empty
    when LM Studio is too old to say: then nothing is known to be wrong."""
    try:
        listed = await native("GET", "/api/v1/models")
    except LLMError:
        return {}
    return {
        m["key"]: str(m["selected_variant"]).rpartition("@")[2]
        for m in listed.get("models", [])
        if len(m.get("variants") or []) > 1 and m.get("selected_variant")
    }


async def download_status(job_id: str) -> dict:
    """How far a download got: its status, and downloaded_bytes of total_size_bytes."""
    return await native("GET", f"/api/v1/models/download/status/{job_id}")


async def list_models() -> list[str]:
    try:
        res = await connection.client().get(f"{connection.url}/models", timeout=5.0)
        res.raise_for_status()
    except httpx.HTTPError as exc:
        raise LLMError(f"Không kết nối được LM Studio ở {connection.url}") from exc
    ids = [m["id"] for m in res.json().get("data", [])]
    return [i for i in ids if "embed" not in i.lower()]


async def is_loaded(model: str) -> bool:
    # LM Studio's native API reports load state; the OpenAI-compatible one does not.
    url = native_url(f"/api/v0/models/{model}")
    try:
        res = await connection.client().get(url, timeout=5.0)
        return res.status_code == 200 and res.json().get("state") == "loaded"
    except httpx.HTTPError, ValueError:
        return False


def server_error(status: int, body: str, model: str) -> str:
    """What went wrong on LM Studio's side, in a line the learner can act on. Its JSON errors carry a message; its
    500 errors are an HTML page, of which only the text matters. The commonest case gets its own words: the model
    does not fit in memory, which happens when another model is still loaded."""
    try:
        detail = str(json.loads(body)["error"]["message"])
    except ValueError, KeyError, TypeError:
        detail = " ".join(re.sub(r"<[^>]+>", " ", re.sub(r"<title>.*?</title>", "", body, flags=re.S)).split())
    if "insufficient system resources" in detail.lower():
        return (
            f"LM Studio không đủ RAM để load {model}. Unload model khác trong LM Studio "
            "(lms unload --all) hoặc chọn model nhỏ hơn."
        )
    return f"LM Studio báo lỗi {status}: {detail[:200]}"


def parse_json(text: str) -> dict:
    # Reasoning models sometimes wrap the JSON in prose or code fences.
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.S)
        if not match:
            raise LLMError("Model không trả về JSON hợp lệ", retryable=True) from None
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise LLMError("Model không trả về JSON hợp lệ", retryable=True) from exc


async def complete_json(
    model: str,
    messages: list[dict],
    schema: dict,
    name: str,
    temperature: float = 0.3,
    max_tokens: int = 800,
    check=None,
    prefer=None,
) -> dict:
    # Constrained decoding occasionally runs away into garbage; cap it, check every string for degenerate output,
    # and try once more. The retry samples hotter, since at a low temperature the model tends to repeat the same
    # garbage. check adds the rules of one call.
    for attempt in range(2):
        try:
            data = await complete_json_once(model, messages, schema, name, temperature + 0.3 * attempt, max_tokens)
            if looks_broken(*strings(data)):
                raise LLMError("Model trả lời bị lỗi, thử lại nhé", retryable=True)
            if check:
                check(data)
            # prefer is a wish rather than a rule: it can trigger the retry, but the retry's answer stands.
            if prefer and not attempt:
                prefer(data)
            return data
        except LLMError as exc:
            if attempt or not exc.retryable:
                raise
    raise AssertionError("unreachable")


# Models that refused reasoning_effort, so later calls leave it out.
NO_REASONING_SETTING: set[str] = set()


async def complete_json_once(
    model: str, messages: list[dict], schema: dict, name: str, temperature: float, max_tokens: int
) -> dict:
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": name, "strict": True, "schema": schema},
        },
    }
    # Thinking models (gemma-4-26b-a4b) otherwise think for hundreds of tokens before every answer: the short token
    # caps run out mid-thought and the call fails as "too long". None of these calls needs it. A model that does
    # not take the setting is asked again without it, and remembered.
    if model not in NO_REASONING_SETTING:
        payload["reasoning_effort"] = "none"
    try:
        async with traffic.turn():
            res = await connection.client().post(f"{connection.url}/chat/completions", json=payload)
            if res.status_code == 400 and "reasoning_effort" in payload and "reasoning" in res.text.lower():
                NO_REASONING_SETTING.add(model)
                del payload["reasoning_effort"]
                res = await connection.client().post(f"{connection.url}/chat/completions", json=payload)
    except httpx.HTTPError as exc:
        raise LLMError(f"Không kết nối được LM Studio ở {connection.url}") from exc
    if res.status_code >= 400:
        raise LLMError(server_error(res.status_code, res.text, model))
    choice = res.json()["choices"][0]
    if choice.get("finish_reason") == "length":
        raise LLMError("Model trả lời quá dài, thử gửi lại", retryable=True)
    return parse_json(choice["message"].get("content") or "")

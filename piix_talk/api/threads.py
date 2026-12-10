"""Threads (direct messages and group channels), the cast, models, the learner's profile and status, and unread
counts."""

from dataclasses import asdict
from datetime import timedelta

from fastapi import APIRouter, Path

from .. import cast, config, db, llm
from .common import current_status, learner_name, start_topic, thread_config
from .schemas import ModelChoice, NewTopic, Profile, ServerAddress, StatusChoice

router = APIRouter()


@router.get("/api/meta")
async def meta():
    return {
        "registers": {"casual": "Thân mật", "professional": "Trang trọng"},
        "people": {
            k: {"name": v["name"], "role": v["role"], "register": v["register"], "topics": v["topics"]}
            for k, v in cast.PEOPLE.items()
        },
        "channels": {
            k: {"name": v["name"], "members": v["members"], "topics": v["topics"]} for k, v in cast.CHANNELS.items()
        },
    }


@router.get("/api/models")
async def models():
    """The tested models, each with whether LM Studio has it, and the one in use: the learner's choice while LM
    Studio has it, else the first tested model it has."""
    available = await llm.list_models()
    chosen = db.get_setting("model")
    if chosen not in available or chosen not in llm.TESTED_IDS:
        chosen = llm.default_model(available)
    # A model with several builds is listed with the one LM Studio serves, so the page can say when it is not the
    # one that was measured.
    serves = await llm.selected_variants()
    listed = [{**asdict(m), "downloaded": m.id in available, "serves": serves.get(m.id, "")} for m in llm.TESTED]
    return {"models": listed, "current": chosen}


@router.put("/api/models")
async def choose_model(body: ModelChoice):
    db.set_setting("model", body.model)
    return {"current": body.model}


@router.post("/api/models/download")
async def download_model(body: ModelChoice):
    """Start downloading a tested model in LM Studio; the page follows the job until it is done."""
    tested = next(m for m in llm.TESTED if m.id == body.model)
    return await llm.download(tested.id, tested.variant)


@router.get("/api/models/download/{job_id}")
async def download_progress(job_id: str = Path(pattern=r"^[\w-]{1,64}$")):
    return await llm.download_status(job_id)


@router.get("/api/lmstudio")
def lmstudio_address():
    """Where the app looks for LM Studio, and the address from LMSTUDIO_URL it falls back to."""
    return {"url": llm.server_url(), "default": config.LMSTUDIO_URL}


@router.put("/api/lmstudio")
async def set_lmstudio_address(body: ServerAddress):
    """Use LM Studio at another address from now on, kept across restarts, and say whether it answers. It is saved
    even when it does not: LM Studio may simply not be started yet."""
    db.set_setting("lmstudio_url", body.url)
    llm.use_server(body.url)
    try:
        found = len(await llm.list_models())
    except llm.LLMError as exc:
        return {"url": llm.server_url(), "ok": False, "error": str(exc)}
    return {"url": llm.server_url(), "ok": True, "models": found}


@router.get("/api/threads/{kind}/{key}")
def thread(kind: str, key: str, before: int | None = None):
    """The thread's latest messages, or the ones before message `before` when scrolling up. A GET changes nothing:
    any website can make the browser send one, so the page marks the thread read with POST .../read."""
    thread_config(kind, key)
    return db.thread_page(kind, key, before)


@router.post("/api/threads/{kind}/{key}/topics")
async def new_topic(kind: str, key: str, body: NewTopic):
    return db.get_conversation(await start_topic(kind, key, body.topic.strip()))


@router.get("/api/status")
def get_status():
    return current_status()


@router.put("/api/status")
def set_status(body: StatusChoice):
    until = ""
    if body.status == "busy" and body.minutes:
        until = db.now(timedelta(minutes=body.minutes))
    db.set_setting("status", body.status)
    db.set_setting("status_until", until)
    return current_status()


@router.get("/api/unread")
def unread():
    return db.unread_counts(learner_name())


@router.post("/api/threads/{kind}/{key}/read")
def read_thread(kind: str, key: str):
    thread_config(kind, key)
    db.mark_read(kind, key)
    return db.unread_counts(learner_name())


@router.get("/api/profile")
def get_profile():
    return {"name": learner_name()}


@router.put("/api/profile")
def set_profile(body: Profile):
    db.set_setting("learner_name", body.name.strip())
    return {"name": learner_name()}

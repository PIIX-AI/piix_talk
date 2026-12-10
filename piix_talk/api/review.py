"""Review: the day's queue, checking cards in the background, preparing and grading a card."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException

from .. import db, llm
from .common import current_model, scene_lines
from .schemas import TZ, ReviewAnswer, ReviewGrade

router = APIRouter()


def review_kind(kind: str) -> str:
    if kind not in db.REVIEW_TABLES:
        raise HTTPException(404, "Không có loại thẻ này")
    return kind


def day_start(tz: int) -> str:
    """Midnight of the learner's today (tz: minutes east of UTC), as a UTC timestamp."""
    midnight = datetime.combine((datetime.now(UTC) + timedelta(minutes=tz)).date(), datetime.min.time(), UTC)
    return (midnight - timedelta(minutes=tz)).isoformat(timespec="seconds")


@router.get("/api/review")
def review(tz: int = TZ):
    # Cards reviewed today, the learner's day, from the review log like the progress page.
    since = day_start(tz)
    return {
        "summary": db.review_summary(since),
        "queue": db.review_queue(since),
        "reviewed_today": db.reviews_since(since),
    }


@router.get("/api/review/summary")
def review_summary(tz: int = TZ):
    # The sidebar badge only needs the counts, not the queue.
    return db.review_summary(day_start(tz))


def card_or_404(kind: str, card_id: int) -> dict:
    card = db.get_card(review_kind(kind), card_id)
    if not card:
        raise HTTPException(404, "Không tìm thấy thẻ")
    return card


@router.post("/api/review/{kind}/{card_id}/prepare")
async def prepare_card(kind: str, card_id: int):
    """Check a card once before it is reviewed; returns the card, or {"skip": true} if it was dropped. A mistake
    must be a real mistake; a phrase is made right and short in its context."""
    card = card_or_404(kind, card_id)
    if not card["checked"]:
        card = await check_card(kind, card)
    return {**card, "skip": card["checked"] < 0}


async def check_card(kind: str, card: dict) -> dict:
    """Have the model make a saved card right, in the chat it came from: a mistake must be a real one, a phrase
    right and short. Returns the card as it is now (checked -1 when dropped or merged into another)."""
    model = await current_model()
    lines = scene_lines(card["scene"])
    if kind == "mistake":
        fields = await llm.prepare_card(model, card["context"], card["prompt"], card["answer"], card["natural"], lines)
        db.set_mistake_checked(card["id"], fields)
    else:
        db.set_phrase_checked(card["id"], await llm.vet_phrase(model, card["answer"], card["prompt"], lines))
    # A phrase merged into an existing one is gone.
    return db.get_card(kind, card["id"]) or {**card, "checked": -1}


# Cards are checked in the background as soon as they are saved, one at a time, so a bad one never reaches the
# review queue and the first review does not wait for the model. A card that fails stays unchecked and is checked
# before its first review instead.
class CardChecker:
    """Checks unchecked cards in the background, one run at a time: asking again while a run is going does nothing,
    because the run picks up cards saved meanwhile before it stops."""

    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        # Running tasks, referenced until done, or one may be garbage-collected mid-way.
        self.tasks: set[asyncio.Task] = set()

    async def run(self) -> None:
        if self.lock.locked():
            return
        # Nobody waits on this task: its calls let the learner's go first.
        llm.BACKGROUND.set(True)
        async with self.lock:
            failed: set[tuple[str, int]] = set()
            while todo := [c for c in db.unchecked_cards() if (c["kind"], c["id"]) not in failed]:
                for item in todo:
                    card = db.get_card(item["kind"], item["id"])
                    try:
                        if card and not card["checked"]:
                            await check_card(item["kind"], card)
                    except llm.LLMError, KeyError, ValueError:
                        failed.add((item["kind"], item["id"]))

    def soon(self) -> None:
        task = asyncio.get_running_loop().create_task(self.run())
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)


checker = CardChecker()


@router.post("/api/review/{kind}/{card_id}/examples")
async def card_examples(kind: str, card_id: int):
    """The card's sentence pattern and examples in other situations, and the meaning of its answer, made once and
    kept with the card."""
    card = card_or_404(kind, card_id)
    if not card["examples"]:
        # A mistake's examples practise the fixed part and its rule, in its sentence.
        if kind == "phrase":
            text, practise, keep = card["answer"], "", ""
        else:
            text, practise = card["fixed_sentence"] or card["answer"], f"{card['answer']} ({card['explain']})"
            keep = card["answer"]
        examples = await llm.card_examples(await current_model(), text, practise, keep)
        card["examples"] = json.dumps({**examples, "v": db.EXAMPLES_VERSION}, ensure_ascii=False)
        db.set_card_examples(kind, card_id, card["examples"])
    return json.loads(card["examples"])


def paraphrases(card: dict) -> list[str]:
    return [p["en"] for p in json.loads(card["examples"] or "{}").get("paraphrases", [])]


@router.post("/api/review/{kind}/{card_id}/dismiss")
def dismiss_card(kind: str, card_id: int):
    # The learner judged the card wrong or not worth learning: hide it from review and its list.
    card_or_404(kind, card_id)
    db.drop_card(kind, card_id)
    return {"ok": True}


@router.post("/api/review/{kind}/{item_id}/check")
async def check_review(kind: str, item_id: int, body: ReviewAnswer):
    card = card_or_404(kind, item_id)
    if body.retry:
        db.log_review_fix(kind, item_id)
    return await llm.check_answer(
        await current_model(),
        kind,
        card["prompt"],
        card["answer"],
        body.answer,
        sentence=card["sentence"],
        fixed=card["fixed_sentence"],
        rule=card["explain"],
        # Other fixes the card lists are right too, and for a phrase other ways to say it. (A mistake's paraphrases
        # are whole sentences that may avoid the very rule being practised, so the model judges those.)
        also=(*json.loads(card["also_right"]), *(paraphrases(card) if kind == "phrase" else ())),
    )


@router.post("/api/review/{kind}/{item_id}/grade")
def grade_review(kind: str, item_id: int, body: ReviewGrade):
    result = db.grade_review(review_kind(kind), item_id, body.grade)
    if not result:
        raise HTTPException(404, "Không tìm thấy thẻ")
    return result

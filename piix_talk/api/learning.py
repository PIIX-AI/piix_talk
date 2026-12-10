"""Learning outside the chat: the Translate tab, saved phrases, the mistakes list, the progress page and the
session recap."""

from fastapi import APIRouter, Query

from .. import db, llm, progress
from .common import current_model, phrase_context, scene_lines
from .review import checker
from .schemas import TZ, NewPhrase, TranslateRequest

router = APIRouter()


@router.get("/api/progress")
def progress_page(
    tz: int = TZ,
    span: str = Query(default="30", pattern="^(7|30|90|365|all)$"),
    year: int | None = None,
):
    """Progress in the learner's time zone (tz: minutes east of UTC) over a span, with one year's calendar."""
    return progress.build(tz, span, year)


@router.get("/api/recap")
def recap():
    """What the latest study session brought, and a short quiz on it to end with."""
    session = db.last_session()
    if not session:
        return {"messages": 0}
    since, until = session
    data = db.session_recap(since)
    feedbacks = [m["feedback"] or {} for m in data["messages"]]
    graded = [f for f in feedbacks if f and not f.get("failed") and not f.get("skipped")]
    tries = [f["retry"] for f in feedbacks if f.get("retry", {}).get("verdict") not in (None, "skipped")]
    mistakes, phrases = data["mistakes"][:6], data["phrases"][:8]
    # The quiz mixes this session's mistakes and new phrases, five cards at most.
    quiz_mistakes = db.review_items("mistake", [m["id"] for m in mistakes[:3]])
    quiz_phrases = db.review_items("phrase", [p["id"] for p in phrases[: 5 - len(quiz_mistakes)]])
    quiz = db.interleave(quiz_mistakes, quiz_phrases)
    return {
        "since": since,
        "until": until,
        "messages": len(data["messages"]),
        "graded": len(graded),
        "clean": sum(1 for f in graded if not f.get("errors")),
        "fixed": sum(map(progress.self_fixed, tries)),
        "tried": len(tries),
        "mistakes": mistakes,
        "phrases": phrases,
        "patterns": [f["pattern"] for f in feedbacks if f.get("pattern", {}).get("pattern")][:4],
        "used": [en for f in feedbacks for en in f.get("used", [])],
        "quiz": quiz,
    }


@router.post("/api/phrases")
async def add_phrase(body: NewPhrase):
    """Save an English phrase or sentence for review, after the model has made it right and as short as it can
    be in its context. Returns what was saved, or {"skip": true} if it was not worth a card."""
    model = await current_model()
    en, vi = body.en.strip(), body.vi.strip()
    context = phrase_context(body.message_id) if body.message_id else ""
    try:
        # The check writes the Vietnamese meaning when there is none.
        card = await llm.vet_phrase(model, en, vi, scene_lines(context))
        checked = 1
    except llm.LLMError:
        # Save it as it is; it is checked again before its first review.
        card, checked = {"en": en, "vi": vi}, 0
    if card is None:
        return {"skip": True, "en": en, "vi": vi}
    if not card["vi"]:
        card["vi"] = await llm.translate(model, card["en"])
    db.save_phrases(None, [card], context, checked)
    if not checked:
        checker.soon()
    return {**card, "changed": card["en"] != en}


@router.post("/api/translate")
async def translate_text(body: TranslateRequest):
    return await llm.dictionary(await current_model(), body.text.strip())


@router.get("/api/mistakes")
def mistakes():
    return {"stats": db.mistake_stats(), "items": db.list_mistakes()}


@router.post("/api/mistakes/sort")
async def sort_mistakes():
    """Give a batch of old, coarsely sorted mistakes their fine kind; the page calls it until none are left."""
    batch = db.unsorted_mistakes(15)
    if batch:
        db.set_mistake_kinds(await llm.classify_mistakes(await current_model(), batch), [m["id"] for m in batch])
    return {"sorted": len(batch), "left": len(db.unsorted_mistakes(1))}


@router.delete("/api/mistakes/{mistake_id}")
def delete_mistake(mistake_id: int):
    db.delete_mistake(mistake_id)
    return {"ok": True}

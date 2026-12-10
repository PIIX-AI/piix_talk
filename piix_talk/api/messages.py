"""The learner's messages: sending a turn, the correction and its fix-until-right flow, and the help around a
message (hints, patterns, suggestions, explanations, translations)."""

from fastapi import APIRouter, HTTPException

from .. import cast, db, llm
from ..text import corrected_sentence, fixed_message, replace_first, shares_words, uses_phrase
from .common import current_model, learner_name, message_or_404, phrase_context, save_replies, thread_of
from .review import checker
from .schemas import Like, NewTurn, RetryAnswer

router = APIRouter()


@router.post("/api/messages/{message_id}/like")
def like_message(message_id: int, body: Like):
    """A like on the last message closes the conversation, so the next ping brings a new topic."""
    message_or_404(message_id, "assistant")
    return db.update_feedback(message_id, liked=body.liked)


@router.post("/api/conversations/{conversation_id}/turns")
async def add_turn(conversation_id: int, body: NewTurn):
    conv = db.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(404, "Không tìm thấy hội thoại")
    text = body.text.strip()
    result = await llm.turn(await current_model(), {**conv, "learner": learner_name()}, text)

    keys = ("natural", "vi_phrases", "errors", "note", "failed", "skipped")
    feedback = {k: result[k] for k in keys if k in result}
    if result["reactions"]:
        feedback["reactions"] = result["reactions"]
    if used := use_targets(conv, text, feedback):
        feedback["used"] = used
    message_id = db.add_message(conversation_id, "user", text, feedback)
    save_replies(conversation_id, result["replies"])
    if thread := thread_of(conv):
        db.mark_read(*thread)
    if (
        not feedback.get("failed")
        and not feedback.get("skipped")
        and (fix := save_learning(conversation_id, message_id, feedback))
    ):
        db.update_feedback(message_id, **fix)
    return db.get_conversation(conversation_id)


def use_targets(conv: dict, text: str, feedback: dict) -> list[str]:
    """Practice targets the learner just used, correctly: each counts as a successful review of its phrase."""
    mistakes = [e["wrong"] for e in feedback.get("errors", [])]
    used = []
    for target in conv["targets"]:
        if target["used"] or not uses_phrase(text, target["en"]):
            continue
        if any(shares_words(wrong, target["en"]) for wrong in mistakes):
            continue  # used it, but that is where the mistake is
        target["used"] = True
        db.grade_review("phrase", target["id"], "good")
        used.append(target["en"])
    if used:
        db.set_targets(conv["id"], conv["targets"])
    return used


def save_learning(conversation_id: int, message_id: int, feedback: dict) -> dict:
    """Phrases and the message's main mistake go to review: one card per message, and only for a real grammar
    mistake, since more cards than the learner can review teach nothing. Returns the feedback fields for the
    learner's own fix, which they try before seeing the answer: quiz is "mistake" for a grammar mistake (with its
    card_id) or "wording" for a better way to say it; nothing when there is nothing to fix."""
    note = feedback["note"]
    fixable = bool(note["has_issue"] and note["wrong"] and note["right"])
    grammar = fixable and note["category"] in llm.GRAMMAR_CATEGORIES
    if not (feedback["vi_phrases"] or grammar):
        return {"quiz": "wording", "card_id": None} if fixable else {}
    scene = phrase_context(message_id)
    if feedback["vi_phrases"]:
        db.save_phrases(conversation_id, feedback["vi_phrases"], scene)
    card_id = db.save_mistake(conversation_id, message_id, note, scene) if grammar else None
    checker.soon()
    if not fixable:
        return {}
    return {"quiz": "mistake" if grammar else "wording", "card_id": card_id}


@router.post("/api/messages/{message_id}/grade")
async def regrade_message(message_id: int):
    message = message_or_404(message_id, "user")
    conv = db.get_conversation(message["conversation_id"])
    # Grade it with the chat as it was when the learner wrote it.
    conv["messages"] = [m for m in conv["messages"] if m["id"] < message_id]
    feedback = await llm.grade(await current_model(), conv, message["content"])
    # The new correction replaces the old one, including the mistakes it sent to review.
    db.undo_message_mistakes(message_id)
    feedback.update(save_learning(conv["id"], message_id, feedback))
    db.set_feedback(message_id, feedback)
    return feedback


@router.post("/api/messages/{message_id}/retry")
async def retry_message(message_id: int, body: RetryAnswer):
    """The learner's own fix of their main mistake: they try until it is right. An empty answer shows them the answer,
    but the fix stays open until they type it right themselves. Right at the first try counts as a successful review
    of the card, after more tries as a hard one; after seeing the answer the card keeps its schedule."""
    message = message_or_404(message_id, "user")
    feedback = message["feedback"] or {}
    note = feedback.get("note") or {}
    answer = body.answer.strip()
    last = feedback.get("retry") or {}
    tried = last.get("tries", 0)
    if last.get("verdict") == "correct":
        # Already fixed: a late click (another tab, a double click) changes nothing.
        return feedback
    if not note.get("has_issue"):
        return db.update_feedback(message_id, retry={"verdict": "skipped", "tries": tried})
    if not answer:
        # Seeing the answer keeps the last try on screen and the box open: typing it right is still the practice.
        # The answer is their own message with the part fixed, so they see where it goes.
        db.log_chat_fix(message_id, "show")
        shown = replace_first(message["content"], note["wrong"], note["right"])
        return db.update_feedback(message_id, retry={**last, "shown": True, "answer_sentence": shown})
    db.log_chat_fix(message_id, "fix")
    tries = tried + 1
    check = await llm.check_answer(
        await current_model(),
        "mistake",
        note["wrong"],
        note["right"],
        answer,
        sentence=message["content"],
        fixed=feedback.get("natural", ""),
        rule=note.get("explain_vi", ""),
    )
    # The last try's fields give way to this one's; whether the answer was seen stays.
    retry = {**last, **check, "answer": answer, "tries": tries}
    shown = retry.get("shown", False)
    if check["verdict"] == "correct":
        # The message as fixed, shown next to the old one.
        retry["fixed"] = fixed_message(message["content"], note["wrong"], answer)
        if feedback.get("card_id") and not shown:
            db.grade_review("mistake", feedback["card_id"], "good" if tries == 1 else "hard", source="retry")
    return db.update_feedback(message_id, retry=retry)


@router.post("/api/messages/{message_id}/guide")
async def message_guide(message_id: int):
    """Help for fixing the main mistake of a message, made once and kept with its feedback."""
    message = message_or_404(message_id, "user")
    feedback = message["feedback"] or {}
    note = feedback.get("note") or {}
    if not note.get("has_issue"):
        raise HTTPException(400, "Tin này không có lỗi")
    if "guide" not in feedback:
        corrected = corrected_sentence(feedback.get("natural", ""), message["content"], note["wrong"], note["right"])
        guide = await llm.mistake_guide(
            await current_model(), message["content"], note["wrong"], note["right"], corrected
        )
        feedback = db.update_feedback(message_id, guide=guide)
    return feedback["guide"]


@router.post("/api/messages/{message_id}/pattern")
async def message_pattern(message_id: int):
    """The reusable sentence pattern of a learner message, worked out once and kept with its correction."""
    message = message_or_404(message_id, "user")
    feedback = message["feedback"] or {}
    if "pattern" not in feedback:
        # The corrected sentence makes a better frame than one with mistakes or Vietnamese in it.
        sentence = feedback.get("natural") or message["content"]
        pattern = await llm.sentence_pattern(await current_model(), sentence)
        feedback = db.update_feedback(message_id, pattern=pattern)
    return feedback["pattern"]


@router.post("/api/conversations/{conversation_id}/suggest")
async def suggest(conversation_id: int):
    """Replies the learner could send next; not saved, since they depend on the moment."""
    conv = db.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(404, "Không tìm thấy hội thoại")
    return {"suggestions": await llm.suggest_replies(await current_model(), conv, learner_name())}


@router.post("/api/messages/{message_id}/explain")
async def explain(message_id: int):
    """What a member's message means, with its idioms and slang, worked out once and kept with the message."""
    message = message_or_404(message_id, "assistant")
    feedback = message["feedback"] or {}
    if "explain" not in feedback:
        speaker = cast.PEOPLE.get(message.get("speaker") or "", {}).get("name", "")
        explained = await llm.explain_message(await current_model(), message["content"], speaker)
        feedback = db.update_feedback(message_id, explain=explained)
    return feedback["explain"]


@router.post("/api/messages/{message_id}/translate")
async def translate_message(message_id: int):
    message = message_or_404(message_id, "assistant")
    # The relationship sets the tone of the Vietnamese: a client or a manager is not greeted like a friend.
    register = db.conversation_register(message["conversation_id"])
    vi = await llm.translate(await current_model(), message["content"], register)
    return db.update_feedback(message_id, reply_vi=vi)

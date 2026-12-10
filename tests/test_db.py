"""Queries whose shape was tuned for speed, checked for the answers they must keep giving."""

from piix_talk import db, progress
from piix_talk.api.pings import Planner
from piix_talk.db.connection import connect


def test_unread_counts_only_messages_after_the_last_read():
    db.init()
    conv = db.create_conversation("person", "taylor", "casual", "weekend", [])
    db.add_message(conv, "assistant", "Hi @Linh, are you around?", speaker="taylor")
    db.add_message(conv, "user", "Yes!")
    unread = db.unread_counts("Linh")
    assert unread["counts"]["person:taylor"] == 1
    assert unread["mentions"]["person:taylor"] == 1

    db.mark_read("person", "taylor")
    # Pretend the read was a minute ago and one new message came after it, as timestamps have one-second precision.
    with connect() as c:
        c.execute("UPDATE reads SET read_at = '2000-01-01T00:00:00+00:00' WHERE thread = 'person:taylor'")
        c.execute("UPDATE messages SET created_at = '1999-01-01T00:00:00+00:00' WHERE conversation_id = ?", (conv,))
    new = db.add_message(conv, "assistant", "Lunch later?", speaker="taylor")
    assert db.unread_counts("Linh")["counts"]["person:taylor"] == 1
    assert "person:taylor" not in db.unread_counts("Linh")["mentions"]

    with connect() as c:
        c.execute("UPDATE reads SET read_at = '2999-01-01T00:00:00+00:00' WHERE thread = 'person:taylor'")
    assert "person:taylor" not in db.unread_counts("Linh")["counts"]
    assert new


def test_mistake_list_carries_only_what_a_card_shows():
    db.init()
    conv = db.create_conversation("person", "alex", "casual", "trip", [])
    msg = db.add_message(conv, "user", "I go there yesterday.")
    db.save_mistake(conv, msg, {"wrong": "go", "right": "went", "category": "past", "explain_vi": "Quá khứ."}, "{}")
    item = next(m for m in db.list_mistakes() if m["wrong"] == "go")
    assert set(item) == {"id", "category", "wrong", "right", "explain", "times", "created_at"}


def test_memo_keeps_one_value_per_key():
    memo = progress.Memo()
    assert memo.get(("a",)) is None
    assert memo.put(("a",), {"x": 1}) == {"x": 1}
    assert memo.get(("a",)) == {"x": 1}
    assert memo.get(("b",)) is None


def test_planner_hands_out_each_plan_once_and_drops_old_ones():
    planner = Planner()
    first = planner.add({"action": "topic"})
    ids = [planner.add({"action": "dm"}) for _ in range(Planner.KEEP)]
    assert planner.take(first) is None
    assert planner.take(ids[-1]) == {"action": "dm"}
    assert planner.take(ids[-1]) is None
    assert len(planner.plans) == Planner.KEEP - 1

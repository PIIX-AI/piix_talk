"""Progress: what the learner did each day, over any span from a week to all time, and what to be proud of."""

from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from statistics import median

from . import db

# The spans the page offers, in days ("all" goes back to the first day studied), and how each is bucketed in the
# charts: a bar a day for a week or a month, a week for three months, a month for a year and longer.
SPANS = {"7": (7, "day"), "30": (30, "day"), "90": (90, "week"), "365": (365, "month"), "all": (None, "month")}

# Events closer than this belong to one sitting: the time between them counts as study time.
SITTING_GAP = timedelta(minutes=15)
# Each message or review takes about this long on its own (reading, typing).
EVENT_MINUTES = 1
# A mistake made again at least this long after the first time is an old mistake coming back: the one number
# that says whether learning stuck, unlike counts of practice, which grow with effort alone.
REPEAT_AFTER = timedelta(days=7)
# Days of study before "a usual day" means anything.
USUAL_DAYS = 3

# Milestones, each a ladder: the next rung is the goal shown under the badge.
ACHIEVEMENTS = [
    # Messages are part of the practice count: a ladder of their own would be the same badge twice.
    ("actions", "✍️", "Lượt luyện viết", [10, 100, 500, 1000, 5000, 10000]),
    ("best_streak", "🔥", "Chuỗi ngày dài nhất", [3, 7, 30, 100, 365]),
    ("active_days", "📅", "Ngày có học", [7, 30, 100, 365, 730]),
    ("mastered", "🧠", "Thẻ đã thuộc", [10, 50, 100, 500, 1000]),
    ("fixed", "🩹", "Lỗi tự sửa được", [10, 50, 200, 1000]),
    ("hours", "⏱️", "Giờ học", [1, 10, 50, 100, 500]),
]


def local(ts: str, offset: timedelta) -> datetime:
    return datetime.fromisoformat(ts) + offset


def empty_day(day: date) -> dict:
    return {
        "date": day.isoformat(),
        # actions: every time the learner wrote and sent something: messages, tries at fixing one, review answers.
        "actions": 0,
        "messages": 0,
        "tries": 0,
        "graded": 0,
        "clean": 0,
        "fixed": 0,
        "reviews": 0,
        "words": 0,
        # Grammar mistakes and the words of the graded messages they were found in, for mistakes per 100 words:
        # unlike the share of correct sentences, writing shorter, easier sentences does not flatter it.
        "errors": 0,
        "graded_words": 0,
        "minutes": 0,
    }


def rate(days: list[dict], part: str, whole: str, digits: int | None = None) -> float | None:
    """How many `part` there are per 100 `whole` over these days, or None when there is no `whole` at all."""
    total = sum(d[whole] for d in days)
    return round(100 * sum(d[part] for d in days) / total, digits) if total else None


def accuracy(days: list[dict]) -> int | None:
    """Share of graded messages without a grammar mistake, in percent; None with nothing graded."""
    return rate(days, "clean", "graded")


def per_100(days: list[dict]) -> float | None:
    """Grammar mistakes per 100 graded words."""
    return rate(days, "errors", "graded_words", 1)


def summary(days: list[dict]) -> dict:
    messages = sum(d["messages"] for d in days)
    return {
        "actions": sum(d["actions"] for d in days),
        "messages": messages,
        "tries": sum(d["tries"] for d in days),
        "accuracy": accuracy(days),
        "reviews": sum(d["reviews"] for d in days),
        "fixed": sum(d["fixed"] for d in days),
        "minutes": sum(d["minutes"] for d in days),
        "words": round(sum(d["words"] for d in days) / messages, 1) if messages else None,
        "errors_per_100": per_100(days),
        "active_days": sum(1 for d in days if d["actions"]),
    }


def self_fixed(retry: dict) -> bool:
    """A chat mistake the learner fixed themselves: typed right without seeing the answer first."""
    return retry.get("verdict") == "correct" and not retry.get("shown")


def study_minutes(times: list[datetime]) -> int:
    """Time spent in one day, from when things happened: the gaps inside each sitting, and a little per event."""
    times = sorted(times)
    gaps = sum(
        ((b - a) for a, b in zip(times, times[1:], strict=False) if b - a <= SITTING_GAP),
        timedelta(),
    )
    return round(gaps.total_seconds() / 60 + EVENT_MINUTES * len(times))


def streaks(active: list[bool]) -> tuple[int, int]:
    """The current streak (still alive today until the day ends) and the longest one."""
    current, i = 0, len(active) - (1 if active[-1] else 2)
    while i >= 0 and active[i]:
        current, i = current + 1, i - 1
    best = run = 0
    for on in active:
        run = run + 1 if on else 0
        best = max(best, run)
    return current, best


def bucket_start(day: date, size: str) -> date:
    if size == "week":
        return day - timedelta(days=day.weekday())
    if size == "month":
        return day.replace(day=1)
    return day


def achievements(totals: dict) -> list[dict]:
    out = []
    for key, icon, title, rungs in ACHIEVEMENTS:
        value = totals[key]
        reached = [r for r in rungs if value >= r]
        goal = next((r for r in rungs if value < r), None)
        out.append(
            {
                "icon": icon,
                "title": title,
                "value": value,
                "level": len(reached),
                "goal": goal,
                "reached": reached[-1] if reached else 0,
            }
        )
    return out


# The per-day tables, kept between requests until something new is saved: changing the span or the year only
# slices them again instead of reading the whole history.
class Memo:
    """One value kept with the key it was computed for; a different key means it is stale."""

    def __init__(self) -> None:
        self.key = None
        self.value = None

    def get(self, key):
        return self.value if self.key == key else None

    def put(self, key, value):
        self.key, self.value = key, value
        return value


_cache = Memo()


def day_tables(tz_minutes: int) -> dict:
    """Every day from the first one studied to today (empty days too, for streaks and calendars), with what was
    done in it: counts, and for each day the kinds of mistake, who the learner talked to, and the hours."""
    offset = timedelta(minutes=tz_minutes)
    today = (datetime.now(UTC) + offset).date()
    key = (tz_minutes, today, db.activity_version())
    if (tables := _cache.get(key)) is not None:
        return tables
    data = db.activity()
    messages = [(local(m["created_at"], offset), m) for m in data["messages"]]
    reviews = [(local(r["at"], offset), r) for r in data["reviews"]]
    first = min([at.date() for at, _ in messages + reviews] + [today])
    days = {first + timedelta(days=i): empty_day(first + timedelta(days=i)) for i in range((today - first).days + 1)}
    times: dict[date, list[datetime]] = defaultdict(list)
    made_again: list[tuple[int, datetime]] = []
    extra = {name: defaultdict(Counter) for name in ("kinds", "partners", "hours", "hours_graded", "hours_clean")}
    for at, m in messages:
        fb = m["feedback"] or {}
        if fb.get("skipped"):
            continue
        d, day = at.date(), days[at.date()]
        day["messages"] += 1
        day["words"] += len(m["content"].split())
        times[d].append(at)
        extra["hours"][d][at.hour] += 1
        extra["partners"][d][f"person:{m['persona']}" if m["persona"] else f"channel:{m['channel']}"] += 1
        if not fb.get("failed"):
            clean = not fb.get("errors")
            day["graded"] += 1
            day["clean"] += clean
            day["errors"] += len(fb.get("errors", []))
            day["graded_words"] += len(m["content"].split())
            extra["hours_graded"][d][at.hour] += 1
            extra["hours_clean"][d][at.hour] += clean
            extra["kinds"][d].update(e.get("category", "grammar") for e in fb.get("errors", []))
        retry = fb.get("retry") or {}
        # Typed right only after seeing the answer is practice, not a fix found.
        day["fixed"] += self_fixed(retry)
        if fb.get("card_id"):
            made_again.append((fb["card_id"], at))
        day["tries"] += retry.get("tries", 0)
    for at, r in reviews:
        day = days[at.date()]
        # A try at fixing a chat message is time spent (its tries are counted with the message).
        if r["source"] == "chat_fix":
            times[at.date()].append(at)
            continue
        # A try at fixing a review answer is a try, like fixing a chat message.
        if r["source"] == "review_fix":
            day["tries"] += 1
        else:
            day["reviews"] += 1
        times[at.date()].append(at)
    for d, ts in times.items():
        days[d]["minutes"] = study_minutes(ts)
    for day in days.values():
        day["actions"] = day["messages"] + day["tries"] + day["reviews"]
    # Old mistakes coming back, by day: a card made again long after it was first made.
    cards = {c["id"]: c for c in data["mistakes"]}
    made_again += [
        (c["id"], local(c["last_seen_at"], offset)) for c in cards.values() if c["times"] > 1 and c["last_seen_at"]
    ]
    repeats: dict[date, set[int]] = defaultdict(set)
    for card_id, at in made_again:
        card = cards.get(card_id)
        if card and at - local(card["created_at"], offset) >= REPEAT_AFTER:
            repeats[at.date()].add(card_id)
    tables = {
        "today": today,
        "first": first,
        "days": days,
        **extra,
        "repeats": repeats,
        "cards": {i: {**c, "first": local(c["created_at"], offset)} for i, c in cards.items()},
        "saved_days": sorted(local(ts, offset).date() for ts in data["saved"]),
    }
    return _cache.put(key, tables)


def build(tz_minutes: int, span: str = "30", year: int | None = None) -> dict:
    """The progress page, in the learner's own time zone: today and the streak, all-time totals, the charts for a
    span, the year's activity calendar, and the milestones."""
    t = day_tables(tz_minutes)
    today, first, days = t["today"], t["first"], t["days"]
    ordered = list(days.values())
    active = [bool(d["actions"]) for d in ordered]
    streak, best = streaks(active)
    # The usual day, as a reference for today: only once there are a few days to say what usual is, and their middle
    # day rather than the mean, so one heavy first day does not set it.
    studied = [d["actions"] for d in ordered[-15:-1] if d["actions"]]
    graded_days = [d for d in ordered[-8:-1] if d["graded"]]
    total = summary(ordered)
    cards = db.review_summary()
    totals = {
        **total,
        "hours": round(total["minutes"] / 60),
        "best_streak": best,
        "mastered": cards["phrase"]["mastered"] + cards["mistake"]["mastered"],
        "saved": cards["phrase"]["total"] + cards["mistake"]["total"],
        "since": first.isoformat(),
    }

    # The chosen span, bucketed for the charts.
    length, size = SPANS[span]
    start = today - timedelta(days=length - 1) if length else first
    buckets: dict[date, list[date]] = {}
    for d in (start + timedelta(days=i) for i in range((today - start).days + 1)):
        buckets.setdefault(bucket_start(d, size), []).append(d)
    series = [
        {
            "start": b.isoformat(),
            "end": members[-1].isoformat(),
            **summary([days.get(d, empty_day(d)) for d in members]),
            "saved": bisect_right(t["saved_days"], members[-1]),
        }
        for b, members in buckets.items()
    ]

    # Kinds of mistake in the first half of the span against the second, to see which are getting rarer; who the
    # learner talked to, and when in the day.
    in_span = [d for d in days if d >= start]
    early, late, talk, by_hour, graded_hour, clean_hour = (Counter() for _ in range(6))
    for i, d in enumerate(in_span):
        (early if i < len(in_span) // 2 else late).update(t["kinds"].get(d, ()))
        talk.update(t["partners"].get(d, ()))
        by_hour.update(t["hours"].get(d, ()))
        graded_hour.update(t["hours_graded"].get(d, ()))
        clean_hour.update(t["hours_clean"].get(d, ()))
    # "Other grammar" is a catch-all: it names no rule to watch out for.
    categories = [
        {"category": c, "count": early[c] + late[c], "early": early[c], "late": late[c]}
        for c, _ in (early + late).most_common()
        if c != "grammar"
    ][:8]

    # The activity calendar: the last year, or one calendar year.
    years = sorted({d.year for d, on in zip(days, active, strict=False) if on} | {today.year})
    if year in years:
        cal_start, cal_end = date(year, 1, 1), min(date(year, 12, 31), today)
    else:
        cal_start, cal_end = today - timedelta(days=364), today
    calendar = [
        {"date": d.isoformat(), "count": days[d]["actions"] if d in days else 0}
        for d in (cal_start + timedelta(days=i) for i in range((cal_end - cal_start).days + 1))
    ]

    # Old mistakes in the span: those made at least REPEAT_AFTER before its end could come back; how many did.
    could = [c for c in t["cards"].values() if c["first"].date() <= today - REPEAT_AFTER]
    back = Counter(card_id for d in in_span for card_id in t["repeats"].get(d, ()))
    old_mistakes = {
        "old": len(could),
        "repeated": len(back),
        "examples": [
            {"wrong": t["cards"][i]["wrong"], "right": t["cards"][i]["right"]} for i, _ in back.most_common(3)
        ],
        "after_days": REPEAT_AFTER.days,
    }

    return {
        "today": ordered[-1],
        "today_active": active[-1],
        # The usual day: the last seven days before today, for "better than usual".
        "usual_accuracy": accuracy(graded_days) if len(graded_days) >= USUAL_DAYS else None,
        # How much a usual study day holds, from the days studied in the last two weeks.
        "usual_actions": round(median(studied)) if len(studied) >= USUAL_DAYS else None,
        "streak": streak,
        "this_week": summary(ordered[-7:]),
        "last_week": summary(ordered[-14:-7]),
        "totals": totals,
        "span": span,
        "bucket": size,
        "span_summary": summary([days[d] for d in in_span]),
        "series": series,
        "categories": categories,
        "old_mistakes": old_mistakes,
        "partners": [{"thread": thread, "messages": n} for thread, n in talk.most_common(8)],
        "hours": [
            {
                "hour": h,
                "messages": by_hour[h],
                "accuracy": round(100 * clean_hour[h] / graded_hour[h]) if graded_hour[h] else None,
            }
            for h in range(24)
        ],
        "calendar": calendar,
        "calendar_year": year if year in years else None,
        "years": years,
        "achievements": achievements(totals),
    }

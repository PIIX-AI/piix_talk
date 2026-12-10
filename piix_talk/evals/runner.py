"""How accurate the model is at the two judgments the learner relies on: correcting chat messages, and grading
review answers. Runs a fixed set of made-up sentences whose right answers are known through the same code the app
uses, and reports what it got right, what it got wrong, and how stable it is from one run to the next.

    uv run piix-talk-eval                     # the model chosen in the app, one run
    uv run piix-talk-eval --runs 3            # three runs, to see how often the verdict changes
    uv run piix-talk-eval --model openai/gpt-oss-20b --only feedback
    uv run piix-talk-eval --split dev           # the cases prompts are tuned on
    uv run piix-talk-eval --split test --quiet  # the held-out cases: scores only
    uv run piix-talk-eval --jobs 1              # one call at a time, for the time a learner waits
"""

import argparse
import asyncio
import importlib
import json
import pkgutil
import sqlite3
import time
from collections import Counter

from .. import cast, db, llm
from .. import text as text_rules
from ..llm.lmstudio import complete_json
from ..text import contains_words, plain, replace_first
from .cases import SPLITS


def cases(split: str) -> tuple[list, list, list]:
    """The test cases of a split, or of both."""
    names = list(SPLITS) if split == "all" else [split]
    return tuple([case for name in names for case in SPLITS[name][i]] for i in range(3))


def prompt_text() -> str:
    """Every prompt, schema and example the model is shown (the upper-case constants of the llm package, the cast
    and the text rules), as plain words. Settings that are not text, like the model profiles, are read as their
    repr: they hold no words the model sees, and skipping them would hide one that ever did."""
    submodules = [importlib.import_module(f"{llm.__name__}.{m.name}") for m in pkgutil.iter_modules(llm.__path__)]
    modules = [cast, text_rules, *submodules]
    prompts = " ".join(
        plain(json.dumps(v, ensure_ascii=False, default=repr))
        for module in modules
        for k, v in vars(module).items()
        if k.isupper() and isinstance(v, (str, list, dict))
    )
    return f" {prompts} "


def leaked_cases(size: int = 5) -> list[str]:
    """Test sentences whose wording (any run of size words) is also in a prompt: a model shown the answer in its
    prompt is not being measured."""
    prompts = prompt_text()
    texts = {c[1] for name in SPLITS for group in SPLITS[name][:2] for c in group}
    texts |= {c[3] for name in SPLITS for c in SPLITS[name][2]}
    out = []
    for text in texts:
        words = plain(text).split()
        runs = [" ".join(words[i : i + size]) for i in range(len(words) - size + 1)]
        if any(f" {r} " in prompts for r in runs):
            out.append(text)
    return sorted(out)


def app_setting(key: str) -> str:
    """A setting made in the app (the model, the LM Studio address), read without touching anything else in the
    database: "" when there is none."""
    try:
        with sqlite3.connect(f"file:{db.DB_PATH}?mode=ro", uri=True) as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else ""
    except sqlite3.Error:
        return ""


def conversation(partner: str) -> dict:
    return {"messages": [{"role": "assistant", "content": partner, "speaker": "jordan"}], "register": "casual"}


async def feedback_case(model: str, partner: str, text: str) -> dict:
    started = time.monotonic()
    try:
        feedback = llm.clean_feedback(await llm.correction(model, conversation(partner), text), text)
    except llm.LLMError as exc:
        return {"failed": str(exc), "seconds": time.monotonic() - started}
    return {"feedback": feedback, "seconds": time.monotonic() - started}


def judge_correct(out: dict) -> tuple[bool, str]:
    if "failed" in out:
        return False, f"lỗi model: {out['failed']}"
    errors = out["feedback"]["errors"]
    if not errors:
        return True, ""
    return False, "báo sai: " + "; ".join(f"{e['wrong']} → {e['right']}" for e in errors)


def apply_fixes(text: str, errors: list[dict]) -> str:
    """The message with every fix the learner was shown put in place."""
    for e in errors:
        text = replace_first(text, e["wrong"], e["right"])
    return text


def judge_wrong(out: dict, text: str, mistakes: list[tuple[str, list[str]]]) -> tuple[bool, bool, str]:
    """(found every mistake, fixed every one right, what it said). A mistake is fixed when the message, with the
    model's fixes put in, reads one of the right ways: however the model cut the flagged part ("Despite of" ->
    "Despite" fixes it as well as "Despite of the" -> "Despite the"), and a fix that leaves the part wrong ("like
    listen" -> "like listening", still no "to") does not count."""
    if "failed" in out:
        return False, False, f"lỗi model: {out['failed']}"
    errors = out["feedback"]["errors"]
    said = "; ".join(f"{e['wrong']} → {e['right']}" for e in errors) or "không thấy lỗi"
    fixed_text = apply_fixes(text, errors)
    found = fixed = True
    for target, fixes in mistakes:
        # Found: a flagged part shares a word with the mistake.
        found &= any(set(plain(e["wrong"]).split()) & set(plain(target).split()) for e in errors)
        fixed &= any(contains_words(fixed_text, fix) for fix in fixes)
    return found, fixed, said


async def review_case(model: str, case: tuple) -> dict:
    kind, prompt, expected, answer, sentence, fixed, _ = case
    started = time.monotonic()
    try:
        result = await llm.check_answer(model, kind, prompt, expected, answer, sentence, fixed)
    except llm.LLMError as exc:
        return {"failed": str(exc), "seconds": time.monotonic() - started}
    return {**result, "seconds": time.monotonic() - started}


def percent(part: int, whole: int) -> str:
    return f"{round(100 * part / whole)}% ({part}/{whole})" if whole else "-"


def stability(verdicts: list[list]) -> str:
    """Share of cases that got the same verdict on every run."""
    same = sum(1 for runs in verdicts if len(set(runs)) == 1)
    return percent(same, len(verdicts))


class Pool:
    """Runs the model calls of a section a few at a time: LM Studio answers several requests in parallel, so the
    eval takes a fraction of the time. The results come back in the order the calls were made."""

    def __init__(self, jobs: int):
        self.jobs = max(1, jobs)
        self.slots = asyncio.Semaphore(self.jobs)

    async def one(self, call):
        async with self.slots:
            out = await call
        # One dot per call as it ends, so a long run shows how far it got.
        print("·", end="", flush=True)
        return out

    async def all(self, calls: list) -> list:
        return list(await asyncio.gather(*(self.one(c) for c in calls)))

    def grouped(self, flat: list, size: int) -> list[list]:
        return [flat[i : i + size] for i in range(0, len(flat), size)]

    def time_note(self) -> str:
        return "" if self.jobs == 1 else f" ({self.jobs} câu song song: chạy từng câu một sẽ nhanh hơn)"


async def run_feedback(model: str, runs: int, split: str, pool: Pool) -> dict:
    CORRECT, WRONG, _ = cases(split)
    print(f"\n== Sửa câu trong chat ({len(CORRECT)} câu đúng, {len(WRONG)} câu sai, {runs} lượt) ==")
    clean_ok, found, fixed, times, misses = 0, 0, 0, [], []
    verdicts = []
    calls = [feedback_case(model, partner, text) for partner, text in CORRECT for _ in range(runs)]
    calls += [feedback_case(model, partner, text) for partner, text, _ in WRONG for _ in range(runs)]
    grouped = iter(pool.grouped(await pool.all(calls), runs))
    for _, text in CORRECT:
        outs = next(grouped)
        results = [judge_correct(o) for o in outs]
        verdicts.append([ok for ok, _ in results])
        clean_ok += sum(ok for ok, _ in results)
        times += [o["seconds"] for o in outs]
        misses += [("Câu đúng bị báo lỗi", text, why) for ok, why in results if not ok]
    for _, text, mistakes in WRONG:
        outs = next(grouped)
        results = [judge_wrong(o, text, mistakes) for o in outs]
        targets = ", ".join(f"'{t}'" for t, _ in mistakes)
        wanted = "; ".join(" / ".join(f) for _, f in mistakes)
        verdicts.append([(f, x) for f, x, _ in results])
        found += sum(f for f, _, _ in results)
        fixed += sum(x for _, x, _ in results)
        times += [o["seconds"] for o in outs]
        for f, x, said in results:
            if not f:
                misses.append(("Bỏ sót lỗi", text, f"cần sửa {targets}, model: {said}"))
            elif not x:
                misses.append(("Sửa chưa đúng", text, f"mong đợi {wanted}, model: {said}"))
    print()
    n_clean, n_wrong = len(CORRECT) * runs, len(WRONG) * runs
    report = {
        "Câu đúng không bị báo lỗi": percent(clean_ok, n_clean),
        "Câu sai được phát hiện": percent(found, n_wrong),
        "Câu sai được sửa đúng": percent(fixed, n_wrong),
        "Tổng thể (chấm đúng cả câu)": percent(clean_ok + fixed, n_clean + n_wrong),
        "Thời gian trung bình": f"{sum(times) / len(times):.1f}s / câu{pool.time_note()}",
    }
    if runs > 1:
        report["Ổn định giữa các lượt"] = stability(verdicts)
    return {"report": report, "misses": misses}


async def run_review(model: str, runs: int, split: str, pool: Pool) -> dict:
    REVIEW = cases(split)[2]
    print(f"\n== Chấm đáp án khi ôn bài ({len(REVIEW)} câu, {runs} lượt) ==")
    ok_count, total, by, misses, verdicts = 0, 0, Counter(), [], []
    confusion, outcomes = Counter(), []
    grouped = iter(pool.grouped(await pool.all([review_case(model, c) for c in REVIEW for _ in range(runs)]), runs))
    for case in REVIEW:
        allowed, answer = case[6], case[3]
        outs = next(grouped)
        outcomes.append(outs)
        verdicts.append([o.get("verdict", "failed") for o in outs])
        for o in outs:
            total += 1
            verdict = o.get("verdict", "failed")
            by[o.get("by", "failed")] += 1
            right = verdict in allowed
            ok_count += right
            confusion[("/".join(sorted(allowed)), verdict)] += 1
            if not right:
                why = o.get("failed") or o.get("comment_vi", "")
                misses.append(
                    (
                        "Chấm sai",
                        f"{case[1]} → {answer}",
                        f"mong đợi {'/'.join(sorted(allowed))}, model: {verdict} ({why})",
                    )
                )
    print()
    model_times = [o["seconds"] for runs in outcomes for o in runs if o.get("by") == "model"]
    report = {
        "Chấm đúng": percent(ok_count, total),
        "Đáp án đúng bị chấm sai": percent(
            sum(n for (allowed, v), n in confusion.items() if allowed == "correct" and v != "correct"),
            sum(n for (allowed, _), n in confusion.items() if allowed == "correct"),
        ),
        "Đáp án sai lại được chấm đúng": percent(
            sum(n for (allowed, v), n in confusion.items() if "correct" not in allowed and v == "correct"),
            sum(n for (allowed, _), n in confusion.items() if "correct" not in allowed),
        ),
        # Counts only, so the held-out split can show them: "Almost" for a right answer is a nudge, "Not yet" fails it.
        "Đáp án đúng được chấm là": ", ".join(
            f"{v} {n}" for (allowed, v), n in sorted(confusion.items()) if allowed == "correct"
        ),
        "Chấm bằng": ", ".join(f"{k} {n}" for k, n in by.most_common()),
        "Thời gian trung bình": (
            f"{sum(model_times) / len(model_times):.1f}s / câu{pool.time_note()}" if model_times else "-"
        ),
    }
    if runs > 1:
        report["Ổn định giữa các lượt"] = stability(verdicts)
    return {"report": report, "misses": misses}


def show(title: str, result: dict, quiet: bool = False) -> None:
    print(f"\n{title}")
    for key, value in result["report"].items():
        print(f"  {key:<32} {value}")
    if result["misses"] and not quiet:
        print("  Chưa đúng:")
        for kind, text, why in result["misses"]:
            print(f"   - [{kind}] {text}\n       {why}")


async def evaluate(model: str, runs: int, only: str, split: str = "all", quiet: bool = False, jobs: int = 1) -> dict:
    print(f"Model: {model} · bộ test: {split} · {llm.profiles.of(model)}")
    results = {}
    try:
        if only in ("all", "feedback"):
            results["feedback"] = await run_feedback(model, runs, split, Pool(jobs))
        if only in ("all", "review"):
            results["review"] = await run_review(model, runs, split, Pool(jobs))
    finally:
        await llm.close()
    if "feedback" in results:
        show("📝 Sửa câu trong chat", results["feedback"], quiet)
    if "review" in results:
        show("🧠 Chấm đáp án khi ôn bài", results["review"], quiet)
    return results


READY_SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}


async def ready(model: str) -> None:
    """Stop before the first case when the model cannot answer at all (it does not fit in memory, LM Studio is
    down): otherwise every case fails the same way and the report is hundreds of copies of one error."""
    try:
        await complete_json(model, [{"role": "user", "content": "Reply ok."}], READY_SCHEMA, "ready", max_tokens=20)
    except llm.LLMError as exc:
        if not exc.retryable:
            raise SystemExit(f"⛔ {model}: {exc}") from exc


async def run(args: argparse.Namespace) -> tuple[str, dict]:
    """Pick the model and evaluate it in one event loop, which the shared HTTP client is tied to."""
    llm.use_server(app_setting("lmstudio_url"))
    if args.checks != "auto":
        llm.profiles.force(second_look=args.checks == "on", reread=args.checks == "on")
    model = args.model or app_setting("model") or llm.default_model(await llm.list_models())
    await ready(model)
    return model, await evaluate(model, max(1, args.runs), args.only, args.split, args.quiet, args.jobs)


def main() -> None:
    parser = argparse.ArgumentParser(description="Đo độ chính xác của model trên bộ câu mẫu có sẵn đáp án.")
    parser.add_argument("--model", help="model trong LM Studio (mặc định: model đang chọn trong app)")
    parser.add_argument("--runs", type=int, default=1, help="số lượt chạy mỗi câu, để đo độ ổn định")
    parser.add_argument("--only", choices=["all", "feedback", "review"], default="all")
    parser.add_argument(
        "--split", choices=["all", "dev", "test"], default="all", help="dev: để tối ưu, test: giữ riêng"
    )
    parser.add_argument(
        "--quiet", action="store_true", help="chỉ in tỉ lệ, không in từng câu sai (cho bộ test giữ riêng)"
    )
    parser.add_argument(
        "--checks",
        choices=["auto", "on", "off"],
        default="auto",
        help="các bước kiểm tra lại: auto theo hồ sơ của model, on/off để đo chúng",
    )
    parser.add_argument(
        "--jobs", type=int, default=4, help="số câu gửi cho LM Studio cùng lúc (1: đo thời gian chờ thật)"
    )
    parser.add_argument("--out", help="lưu kết quả ra file JSON")
    args = parser.parse_args()
    for text in leaked_cases():
        print(f"⚠️  Câu test có trong prompt: {text}")
    model, results = asyncio.run(run(args))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"model": model, **results}, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()

---
name: ai-accuracy
description: How to change prompts and model post-processing in piix_talk without fooling the measurement - eval splits, writing cases, what counts as a real fix, and the patterns llm/ uses. Use before editing any prompt, schema or check in llm/, or evals/cases.py.
---

# AI accuracy

The two judgments the learner relies on are measured: correcting chat messages (`correction` → `verify_fixes` →
`clean_feedback`) and grading review answers (`check_answer`). The target is 100% on varied, hard cases, reached by
prompt, context and code design.

## The measurement

- `evals/cases.py` has `DEV_*` (tune on these; `SEEN_*`, a burned held-out set, is part of dev) and `TEST_*` (held out).
- `uv run piix-talk-eval --split dev` shows misses. `--split test` / `all` must run with `--quiet`.
- Once a held-out set's misses are read, it is burned: move it into dev and write a new test set.
- `judge_wrong` applies the model's fixes to the message and checks the expected phrases are in the result, so a
  fix that leaves the part wrong ("like listen" → "like listening", no "to") fails.
- A review case is `(kind, prompt, expected, answer, sentence, fixed, allowed_verdicts)`.
- Run twice (`--runs 2`) before believing a 1-case change: stability is about 98–99%, so one flip is often noise.
- `--jobs 4` (default) runs four sentences at once; times are then higher than a learner waits. Use `--jobs 1` to
  measure time. `--checks off` shows what the extra checks add.

## Writing cases

- Synthetic only, never a line from the learner's chats.
- Never copy a case into a prompt, nor a prompt example into a case. `evals.runner.leaked_cases()` must return `[]`.
- Hard but fair: one clear right answer, labelled the way a careful teacher would mark it.
- A correct-English case must be correct to a native speaker, casual forms included ("wanna", "gonna").

## Changing the model's behaviour

In order of preference:

1. A general rule in the prompt ("check the verb of every clause on its own"), with an example that is not an eval
   sentence.
2. A schema that makes the right answer the easy one: ordered reasoning fields before the decision
   (`CHECK_SCHEMA`: meanings, differences, then booleans; the verdict is derived in code).
3. Code that decides from structure: let the model pick, let the code build (`build_skeleton` takes the words to blank
   and builds the hint from the real text; `typed_part` aligns the answer with the sentence).
4. `check` for unusable output, `prefer` for usable but unwanted output. Each `prefer` hit is another full call on a
   local model, so drop a `prefer` whose problem the code already fixes after the call.

5. A second, narrow look: ask again for only what the first pass gets wrong, and let the code compare what the
   model writes down (`reread` reads the corrected message; `second_look` writes "from -> to" and the code compares
   pronouns the texts really contain). A small model extracts better than it compares, but not reliably: check a
   second look on answers said another way (passive, get/receive, borrow/lend) before trusting it.

Avoid word lists that patch one observed output. If one is unavoidable, say why next to it.

## Per-model checks

Prompts are the same for every model. What differs is which extra passes a model gets: `llm/profiles.py`
(`ModelProfile`, `MEASURED`). An unlisted model gets the default. Change a setting only from eval runs with
`--checks on` and `--checks off`, on dev and then held-out, and note the numbers next to it. Judge on the larger sets: on the first, small ones the reread looked like +3 points and
was a loss on the larger held-out set (91% -> 87%). A check that helps on dev can hurt on held-out: the second look halved e4b's passed wrong answers on dev and made held-out right answers
Almost, since a small model reads who does what to whom by subject and object. A check can also only slow a large
model down (26B: same accuracy, +1.6 s per review answer). Never tune prompt text per model: the dev set
is too small for that, and users run models nobody has measured.

## Rules the product depends on

- Grading judges only the marked part; mistakes elsewhere that the learner left alone do not count.
- While the learner fixes a mistake, no text shown to them names the fix (`without_fix` blanks it server-side).
- One question per message, and one question to the learner per group turn (`keep_questions`, the `to` field).
- Coworkers sound like people: `NATIVE_STYLE_RULE` is shared by DM and group prompts; a reply is told which first
  words its last messages used.
- Vietnamese lines follow `VI_TRANSLATION_RULE`: mình/bạn, who is who kept, everyday words translated, tech terms kept.

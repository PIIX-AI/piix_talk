# piix_talk

PIIX Talk: English practice for a Vietnamese learner, chatting with AI coworkers in DMs and group channels. Every
message is corrected, mistakes become spaced-repetition cards, and a progress page tracks skill. FastAPI + vanilla JS
+ SQLite, with a local model in LM Studio. The UI is in Vietnamese; the coworkers write English.

## Commands

```bash
uv run piix-talk                          # http://127.0.0.1:8765 (PORT, PIIX_TALK_DB, LMSTUDIO_URL, RELOAD=1)
uv run ruff check piix_talk tests
uv run ruff format --check piix_talk tests
for f in piix_talk/static/js/*.js; do node --check "$f"; done
uv run pytest -q
uv run piix-talk-eval --split all --quiet # AI accuracy, 4 sentences at once; --runs 2, --checks on|off
```

`tests/` covers the pure text rules, the API, queries and the LM Studio client (a fake server, `httpx.MockTransport`),
on a throwaway database set in `conftest.py`. The quality of model output is measured by `piix-talk-eval`.

## Layout

| Module | Role |
|---|---|
| `app.py` | The FastAPI app: `local_only` middleware, routers, static files, `main()` |
| `config.py` | Settings from the environment or `.env`: `DB_PATH`, `LMSTUDIO_URL`, `PORT`, `RELOAD` |
| `api/` | One `APIRouter` per area, `common.py` for what several share; state in objects (`Planner`, `CardChecker`) |
| `db/` | `schema.py` (schema, `COLUMNS` migrations, `upgrade_messages`), then queries by area, re-exported by `db` |
| `llm/` | Prompts, JSON schemas and model calls by task; `lmstudio.py` is the client; re-exported by `llm` |
| `text.py`, `cast.py` | Pure text rules, and the people and channels |
| `progress.py` | The progress page, computed from `db.activity()` and cached (`Memo`) by `db.activity_version()` |
| `evals/` | The accuracy harness (`runner.py`) and its cases (`cases.py`) |
| `static/js/*.js`, `styles.css` | The UI as ES modules loaded from `main.js`; `core.js` imports nothing |

`text` and `cast` import nothing from the package; `db` and `llm` use them and never import each other. Model calls
go through `complete_json(model, messages, schema, name, check=..., prefer=...)`: `check` raises on unusable output
(retried), `prefer` raises on output that is usable but not wanted (one hotter retry, then accepted).

## Things that will bite

**Never test against the real database.** `data/piix_talk.db` holds the learner's real chats. Copy it
(`cp data/piix_talk.db data/verify-copy.db`) and run with `PIIX_TALK_DB=data/verify-copy.db PORT=8766`. Delete the copy
when done. `data/` is gitignored; keep it that way.

**Bind 127.0.0.1 only.** Never `0.0.0.0`, `::`, tunnels or public hosting. `app.local_only` also refuses requests
whose Host is not a loopback name, and writes from another origin, so other websites cannot reach the API.

**Results come from prompt, context and code design, never from hard-coded test sentences.** No eval sentence in a
prompt, no word list that patches one observed output. `evals.runner.leaked_cases()` warns when a prompt shares a
5-word run with a case; it must stay empty. Prefer a general rule in the prompt or a structural check in code.

**The `test` split is held out.** Tune on `dev`. Run `test` with `--quiet` and never read its misses: a set whose
failures were inspected is burned (`SEEN_*` is the burned one, now part of dev). Add new cases to `DEV_*`.

**The learner retypes until it is right.** No skip, give-up or close button on a fix, in chat or in review. "Xem đáp
án" shows the answer and keeps the box open; a fix typed after seeing it is `shown` and does not count as self-fixed
(`progress.self_fixed`).

**Grading judges only the marked part.** `check_answer` puts the learner's text back into the sentence
(`just_the_part`, `typed_part`, `widened`), so a mistake elsewhere they left alone is not counted against them.

**The model must not hand the learner the answer while they fix it.** The server blanks the fix's words
(`without_fix`, `hint_vi`); the client renders what it gets and does no masking of its own.

**Only tested models** (`llm.TESTED`: `google/gemma-4-e4b`, the default, `google/gemma-4-12b` in its 6bit build, and
`google/gemma-4-26b-a4b-qat`) can be chosen. LM Studio keeps several builds under one id and serves the one selected in
it: `TestedModel.variant` names the measured build, and the dialog warns when LM Studio serves another; the model dialog
downloads a missing one through LM Studio's `/api/v1/models/download`. Add a model to `TESTED` only with its
`piix-talk-eval` numbers in the README. Calls send `reasoning_effort: "none"`: thinking models otherwise spend the token
cap thinking. Model calls nobody waits on set `llm.BACKGROUND` (the card checker, pings): `lmstudio.traffic` holds them
while a learner's call runs. Measure any prompt change with `piix-talk-eval` before and after. Extra passes (reread of a
corrected message, a second look at a review answer; both off, neither helped e4b on held-out) are switched per model in
`llm/profiles.py`, never by prompt text.

**Practice events go in the `reviews` log** (`source`: `review`, `retry`, `review_fix`, `chat_fix`), not into feedback
JSON: `activity_version` keys the progress cache on `MAX(reviews.id)`.

**Synthetic data only** in prompts, eval cases, README and screenshots: no real names or real chat lines.

## Conventions

- Comments say why, in full sentences, like the surrounding code. Python lines up to 120 characters.
- No function defined inside another function, in Python or JS: helpers are module-level functions or methods, and
  what one needs from its caller is passed in (`functools.partial` for `check=`/`prefer=`). Anonymous callbacks
  passed straight to `map`, `filter` or `addEventListener` are fine. No `import` inside a function.
- State that lives across requests or events is an object with methods (`Planner`, `CardChecker`, `Memo`,
  `MentionPicker`), not loose module globals.
- Colours are CSS tokens on `:root` with a dark-mode override; never a literal colour in a rule.
- User-facing text is Vietnamese and addresses the learner as "bạn", written in the code as `t("…")` (`js/i18n.js`)
  with its English in `static/i18n/en.json`; a count takes `{n}` and an `{"one", "other"}` entry. Messages the server
  writes reach the page through `fromServer()`, so a new one needs an English entry too. `tests/test_i18n.py` fails on
  any Vietnamese string in the JS without one. What the model writes for the learner stays Vietnamese.
- Commit or push only when asked.
- README.md documents every user-visible behaviour, Vietnamese first (the app is for Vietnamese speakers) and the same
  content in English below; update both halves with the change. Screenshots live in `docs/screenshots/` and use
  synthetic data only.

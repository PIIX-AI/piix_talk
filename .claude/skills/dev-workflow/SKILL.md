---
name: dev-workflow
description: How to run and try piix_talk safely - LM Studio, the database copy, ports, headless screenshots, cleaning up. Use when starting the app, testing a change in the real UI, or touching anything about serving or data.
---

# Dev workflow

## Running

```bash
uv run piix-talk                     # 127.0.0.1:8765, the learner's real database
RELOAD=1 uv run piix-talk            # auto-reload while editing
```

The app needs LM Studio's server on `http://127.0.0.1:1234/v1` (`LMSTUDIO_URL` to change it). Without it the UI
loads and every AI action reports "Không kết nối được LM Studio". `~/.lmstudio/bin/lms ps` shows what is loaded.

## Trying a change

The learner's real chats live in `data/piix_talk.db`. Never run a test, a script or a second server against it.

```bash
cp data/piix_talk.db data/verify-copy.db
PIIX_TALK_DB=data/verify-copy.db PORT=8766 uv run piix-talk &
# ... curl http://127.0.0.1:8766/api/... or drive the page ...
lsof -tiTCP:8766 -sTCP:LISTEN | xargs kill
rm -f data/verify-copy.db* data/verify.log
```

- Ports 8766 and up are for trials; 8765 is the learner's.
- Keep copies and screenshots inside `data/` (gitignored), never in `/tmp` or the repo tree, and delete them after.
- To reset one message's fix on the copy:
  `sqlite3 data/verify-copy.db "update messages set feedback=json_remove(feedback,'$.retry') where id=<id>"`.

## Screenshots without the shared browser

The Playwright MCP browser may be held by another session. A headless Chromium from the Playwright cache works on its
own:

```python
# data/shots/shoot.py, run with: uv run --with playwright python data/shots/shoot.py
EXE = glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell"))[0]
browser = await p.chromium.launch(executable_path=EXE)
await page.evaluate("document.querySelector('[data-tab=progress]').click()")   # tabs: data-tab=...
await page.evaluate("document.querySelector('[data-thread=\"person:jordan\"]').click()")
```

Check 1280x900 and 390x844, and collect `pageerror` events: a clean page has none.

## Schema changes

New columns go in `COLUMNS` in `db/schema.py` (added on startup). Reshaping old rows goes in `upgrade_messages` in the
same file, which runs on every start and must be idempotent. A change to what card examples contain bumps
`EXAMPLES_VERSION` (`db/cards.py`), which regenerates them lazily.

## Before saying done

`/run-checks`, then `/eval` when a prompt or anything in `llm/` that shapes model output changed. Update README.md.

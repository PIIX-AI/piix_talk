---
description: Run every local check for piix_talk - lint, format, JS syntax, tests, prompt/eval overlap
---

Run these in order and report what passed:

1. `uv run ruff check piix_talk tests`
2. `uv run ruff format --check piix_talk tests`
3. `for f in piix_talk/static/js/*.js; do node --check "$f"; done`
4. `uv run pytest -q`
5. `uv run python -c "from piix_talk.evals.runner import leaked_cases; print(leaked_cases())"` - must print `[]`.

Report failures with the actual output. Do not fix anything unless asked.

---
description: Measure AI accuracy (chat correction and review grading) with piix-talk-eval
argument-hint: "[dev|test|all] [runs]"
---

Measure the model's accuracy with `uv run piix-talk-eval`, split `$1` (default `all`), `--runs $2` (default 2).

- LM Studio must be running with the default model loaded; say so and stop if `/v1/models` does not answer.
- Run it in the background: one run of `all` takes about 10 minutes.
- For `test` or `all`, always pass `--quiet`: the held-out misses must not be read. For `dev`, show the misses.
- Report both blocks (Sửa câu trong chat, Chấm đáp án khi ôn bài) and the stability line, and compare with the last
  result given in this conversation if there is one. A difference within the run-to-run instability is noise; say so.

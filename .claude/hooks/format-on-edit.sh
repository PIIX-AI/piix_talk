#!/bin/bash
# PostToolUse: format and autofix a Python file Claude just wrote. This project uses both the ruff formatter and the
# linter (line length 120), so a file left unformatted fails `ruff format --check`.
set -u

file=$(jq -r '.tool_response.filePath // .tool_input.file_path // empty' 2>/dev/null)
case "$file" in
  *.py) ;;
  *) exit 0 ;;
esac
[ -f "$file" ] || exit 0

repo=$(cd "$(dirname "$0")/../.." && pwd)
cd "$repo" || exit 0
uv run ruff format --quiet "$file" >/dev/null 2>&1
uv run ruff check --fix --quiet "$file" >/dev/null 2>&1
exit 0

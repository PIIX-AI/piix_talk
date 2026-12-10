#!/bin/bash
# PreToolUse: ask before touching files that hold real data, are generated, or whose edit can silently spoil the
# accuracy measurement.
set -u

file=$(jq -r '.tool_input.file_path // empty' 2>/dev/null)
[ -n "$file" ] || exit 0

case "$file" in
  */data/*)
    reason="data/ holds the learner's real chats and is gitignored. Work on a copy (PIIX_TALK_DB=data/verify-copy.db) and never write real data into code, prompts or eval cases." ;;
  */uv.lock)
    reason="uv.lock is generated. Edit pyproject.toml and run \`uv sync\`." ;;
  */piix_talk/evals/cases.py)
    reason="evals/cases.py holds the accuracy sets. New cases go in DEV_*; TEST_* is held out and must not be edited after looking at its misses. Cases must be synthetic and must not appear in any prompt." ;;
  *) exit 0 ;;
esac

jq -n --arg r "$reason" '{
  hookSpecificOutput: {
    hookEventName: "PreToolUse",
    permissionDecision: "ask",
    permissionDecisionReason: $r
  }
}'

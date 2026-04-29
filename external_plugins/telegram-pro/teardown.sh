#!/usr/bin/env bash
# Remove claude-telegram-pro's transcript hook from ~/.claude/settings.json.
# Idempotent — safe to re-run.
set -euo pipefail

SETTINGS="${HOME}/.claude/settings.json"

if ! command -v jq >/dev/null 2>&1; then
  echo "error: jq is required (apt install jq / brew install jq)" >&2
  exit 1
fi

if [[ ! -f "$SETTINGS" ]]; then
  echo "no settings file at $SETTINGS — nothing to do."
  exit 0
fi

cp "$SETTINGS" "${SETTINGS}.bak.$(date +%s)"

tmp="$(mktemp)"
jq '
  if .hooks then
    .hooks.PostToolUse //= []
    | .hooks.Stop //= []
    | .hooks.PostToolUse |= map(select(((.hooks // []) | map(.command // "") | any(test("forward.py"))) | not))
    | .hooks.Stop |= map(select(((.hooks // []) | map(.command // "") | any(test("forward.py"))) | not))
  else . end
' "$SETTINGS" > "$tmp"

mv "$tmp" "$SETTINGS"

echo "removed: forward.py hooks from PostToolUse + Stop"
echo "backup: ${SETTINGS}.bak.*"

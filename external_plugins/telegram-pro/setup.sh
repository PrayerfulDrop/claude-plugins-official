#!/usr/bin/env bash
# Wire claude-telegram-pro's transcript hook into ~/.claude/settings.json.
# Idempotent — safe to re-run. Requires: jq.
set -euo pipefail

PLUGIN_ROOT="$(cd "$(dirname "$0")" && pwd)"
SETTINGS="${HOME}/.claude/settings.json"
HOOK_CMD="python3 ${PLUGIN_ROOT}/forward.py"

if ! command -v jq >/dev/null 2>&1; then
  echo "error: jq is required (apt install jq / brew install jq)" >&2
  exit 1
fi

if [[ ! -f "$SETTINGS" ]]; then
  mkdir -p "$(dirname "$SETTINGS")"
  echo '{}' > "$SETTINGS"
fi

cp "$SETTINGS" "${SETTINGS}.bak.$(date +%s)"

# Idempotent merge: replace any existing PostToolUse/Stop hook entry whose
# command points at *our* forward.py with the canonical entry, and append
# if missing. Other hooks are left alone.
tmp="$(mktemp)"
jq --arg cmd "$HOOK_CMD" '
  .hooks //= {}
  | .hooks.PostToolUse //= []
  | .hooks.Stop //= []
  | .hooks.PostToolUse |= (
      map(select(((.hooks // []) | map(.command // "") | any(test("forward.py"))) | not))
      + [{"hooks":[{"type":"command","command":$cmd}]}]
    )
  | .hooks.Stop |= (
      map(select(((.hooks // []) | map(.command // "") | any(test("forward.py"))) | not))
      + [{"hooks":[{"type":"command","command":$cmd}]}]
    )
' "$SETTINGS" > "$tmp"

mv "$tmp" "$SETTINGS"

echo "wired: PostToolUse + Stop → $HOOK_CMD"
echo "backup: ${SETTINGS}.bak.*"
echo
echo "next: restart Claude Code so it picks up the new hook config."

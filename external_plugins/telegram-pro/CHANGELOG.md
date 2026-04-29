# Changelog

## 0.2.0 — 2026-04-29

### Added

- **Reasoning lane.** `<think>` / `<thinking>` / `<thought>` / `<antthinking>` blocks in the transcript are extracted and routed to a separate "🧠 Reasoning:" message that's edited in place as the block grows — the user sees thought process land live instead of only the final answer.
- **Reply-suppression for transcript bridging.** When the assistant uses the plugin's reply tool, transcript text in the same range is treated as internal commentary and not duplicated into the chat. (Fixes the "end-of-turn summary leaks to Telegram" gotcha that bit early adopters using sidecar transcript hooks.)
- `forward.py` — bundled Python hook that does the transcript reading.
- `setup.sh` / `teardown.sh` — idempotent install/uninstall helpers that wire `forward.py` into `~/.claude/settings.json` (PostToolUse + Stop). Both back up `settings.json` before mutating.

### Bumped plugin version to 0.2.0.

## 0.1.0 — 2026-04-29

Initial release. Drop-in alternative to the official `telegram` plugin.

### Added (vs official `telegram@claude-plugins-official` 0.0.6)

- Renewed typing indicator (4-second tick) — keeps "is typing…" alive for the whole turn instead of clearing after 5 seconds.
- Live status state machine — escalating emoji reactions on the user's message as the turn progresses (thinking → still-thinking → tool/web/code → done/error).
- Stall watchdog — surfaces a "still working…" message after a configurable silence threshold.
- Retry polling with exponential backoff — single `ETIMEDOUT`/`ECONNRESET`/DNS failures no longer kill the polling loop.
- Orphan watchdog — self-terminates when stdin closes (parent Claude Code session went away) instead of lingering.

### Unchanged from upstream

- MCP transport, pairing flow, allowlists, group support.
- `reply` / `react` / `edit_message` tool surface.
- Photo + document attachment handling.
- `access.json` schema and `/telegram:access` skills.

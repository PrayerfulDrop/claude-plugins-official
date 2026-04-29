# Migration: swap daily-driver Telegram to claude-telegram-pro

This is the procedure Aaron runs to switch his live Telegram bot from `~/.claude/plugins-local/telegram` to the new plugin at `~/brian/projects/claude-telegram-pro`. State (pairing, allowlist) is preserved.

## Pre-flight

You're on this conversation. The current Telegram session uses `plugins-local/telegram` and the standalone `~/.claude/hooks/telegram_forward.py` hook. After the swap, the same Telegram bot routes through `claude-telegram-pro` and its bundled `forward.py`.

Memory persists. Git history persists. The Claude Code conversation does not — when you restart the session, this thread closes. That's why there's a paste-prompt at the bottom of this doc.

## Swap commands (paste into your terminal — NOT into Claude Code)

```sh
# 1. Backup current local plugin (rollback target)
mv ~/.claude/plugins-local/telegram ~/.claude/plugins-local/telegram.backup-2026-04-29

# 2. Symlink the new plugin into the same path
ln -s ~/brian/projects/claude-telegram-pro ~/.claude/plugins-local/telegram

# 3. Wire up the v0.2 reasoning-lane hook (replaces the standalone one).
#    Idempotent. Backs up settings.json automatically.
bash ~/brian/projects/claude-telegram-pro/setup.sh

# 4. Park the old standalone hook so it's not used again
mv ~/.claude/hooks/telegram_forward.py ~/.claude/hooks/telegram_forward.py.disabled-2026-04-29

# 5. Verify the symlink + hook are both pointing at the new repo
ls -la ~/.claude/plugins-local/telegram
jq '.hooks' ~/.claude/settings.json
```

## Restart Claude Code

Exit your current Claude Code session (Ctrl-C in the terminal that spawned it). Start a new one. The new session loads the swapped plugin.

## Verify it worked

DM your bot. You should see:

- The same allowlist policy as before (no re-pairing).
- A live status reaction on your message that escalates as the turn progresses.
- A separate "🧠 Reasoning:" message if the assistant uses think-blocks.
- No spurious end-of-turn summary messages from me.

If anything's off, **rollback in one command:**

```sh
rm ~/.claude/plugins-local/telegram \
  && mv ~/.claude/plugins-local/telegram.backup-2026-04-29 ~/.claude/plugins-local/telegram \
  && bash ~/brian/projects/claude-telegram-pro/teardown.sh \
  && mv ~/.claude/hooks/telegram_forward.py.disabled-2026-04-29 ~/.claude/hooks/telegram_forward.py
```

…then restart Claude Code again.

## Paste this into the new Claude Code session to resume

```
We just migrated my Telegram bot from ~/.claude/plugins-local/telegram (the old patched local plugin) to ~/brian/projects/claude-telegram-pro (the new claude-telegram-pro plugin we built). The migration steps in ~/brian/projects/claude-telegram-pro/MIGRATE.md were just executed by me. Memory should already have the project context.

Do these things, in order:
1. Read ~/brian/projects/claude-telegram-pro/MIGRATE.md so you know what just happened.
2. Verify the swap landed: ls -la ~/.claude/plugins-local/telegram should show a symlink → ~/brian/projects/claude-telegram-pro. jq .hooks ~/.claude/settings.json should show only one PostToolUse and one Stop hook, both pointing at the bundled forward.py in the new repo.
3. DM me on Telegram so I can confirm reactions, reasoning lane, and no leak. Tell me to send "test" first.
4. If anything looks broken, walk me through the rollback in MIGRATE.md.

Open questions for v0.3 (deferred from v0.2): live token streaming via editMessageText. Telegram rate-limits edits to ~1/sec/chat. Decide whether the complexity is worth it before building.
```

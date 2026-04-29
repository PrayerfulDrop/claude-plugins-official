# claude-telegram-pro

A Telegram channel for Claude Code. Drop-in alternative to the official `telegram` plugin with live progress signals, resilient polling, and an orphan watchdog.

## Why this exists

The official telegram plugin is a clean, minimal MCP bridge. It's missing a few quality-of-life pieces:

- **Typing indicator clears after 5 seconds.** Telegram requires a renewal heartbeat — without it, longer turns look like the bot died.
- **No live progress.** When Claude is mid-tool-use, the user has no signal anything is happening.
- **Polling dies on a single transient error.** A solitary `ETIMEDOUT` ends the bot's polling loop while the process stays alive — the bot looks online but is deaf.
- **Orphaned servers linger.** If the parent Claude Code session is killed hard, the plugin's MCP server keeps running until the OS reaps it.

`claude-telegram-pro` ships those fixes plus a status state machine that escalates emoji reactions through the lifetime of a turn (thinking → tool → still working → done/error).

## Features

| | Official `telegram` | `claude-telegram-pro` |
|---|---|---|
| Pairing + allowlist + group support | ✅ | ✅ |
| `reply` / `react` / `edit_message` tools | ✅ | ✅ |
| Photo + document attachments | ✅ | ✅ |
| Typing indicator | One-shot, clears in 5s | **Renewed every 4s for life of turn** |
| Live status reactions | Single static ack | **Escalating state machine** |
| Stall watchdog | None | **"Still working…" message after silence** |
| Polling resilience | Dies on first transient error | **Retry with exponential backoff** |
| Orphan watchdog | None | **Self-terminates on dead stdin** |
| Reasoning lane (`<think>` content) | Hidden from user | **Live-edited "🧠 Reasoning:" message** |
| Transcript-only commentary | Leaks to chat (with sidecar hooks) | **Suppressed when reply tool was used** |

## Prerequisites

- [Bun](https://bun.sh) — the MCP server runs on Bun. Install with `curl -fsSL https://bun.sh/install | bash`.

## Quick Setup

> Default pairing flow for a single-user DM bot. See [ACCESS.md](./ACCESS.md) for groups and multi-user setups.

**1. Create a bot with BotFather.**

Open a chat with [@BotFather](https://t.me/BotFather) on Telegram and send `/newbot`. BotFather asks for two things:

- **Name** — the display name shown in chat headers (anything, can contain spaces)
- **Username** — a unique handle ending in `bot` (e.g. `my_assistant_bot`)

BotFather replies with a token that looks like `123456789:AAHfiqksKZ8...` — copy the whole thing including the leading number and colon.

**2. Install the plugin.**

```
/plugin install claude-telegram-pro@claude-channels
/reload-plugins
```

**3. Give the server the token.**

```
/telegram:configure 123456789:AAHfiqksKZ8...
```

Writes `TELEGRAM_BOT_TOKEN=...` to `~/.claude/channels/telegram/.env`. You can also write that file by hand, or set the variable in your shell environment — shell takes precedence.

> To run multiple bots on one machine (different tokens, separate allowlists), point `TELEGRAM_STATE_DIR` at a different directory per instance.

**4. Wire up the reasoning-lane hook.**

The `<think>`-block extraction and reply-suppression run in a small Python hook that reads the Claude Code transcript JSONL. Register it once:

```sh
bash setup.sh
```

This is idempotent and writes a backup of `~/.claude/settings.json` before changing anything. To remove later: `bash teardown.sh`.

**5. Relaunch with the channel flag.**

```sh
claude --channels plugin:claude-telegram-pro@claude-channels
```

**6. Pair.**

DM your bot on Telegram — it replies with a 6-character pairing code. In your Claude Code session:

```
/telegram:access pair <code>
```

Your next DM reaches the assistant.

**7. Lock it down.**

Once paired, switch to `allowlist` so strangers don't get pairing-code replies:

```
/telegram:access policy allowlist
```

## Tools exposed to the assistant

| Tool | Purpose |
| --- | --- |
| `reply` | Send to a chat. Takes `chat_id` + `text`, optionally `reply_to` (message ID) and `files` (absolute paths). Auto-chunks text; max 50MB per file. |
| `react` | Add an emoji reaction. Only Telegram's fixed whitelist is accepted (👍 👎 ❤ 🔥 👀 …). |
| `edit_message` | Edit a message the bot previously sent — for interim progress updates that don't ping the user's device. |
| `set_status` | Tell the channel where you are in the turn (thinking, tool, web, code, done, error). The plugin maps this to live emoji reactions on the user's message. |

Inbound messages trigger a typing indicator that's renewed every 4 seconds so the "is typing…" display stays alive for the full turn.

## Access control

See **[ACCESS.md](./ACCESS.md)** for DM policies, groups, mention detection, delivery config, skill commands, and the `access.json` schema.

## Roadmap

**v0.3 — token streaming.** Stream visible assistant text into a single message via `editMessageText` as tokens arrive, instead of sending the final block once it's complete. Telegram rate-limits edits to ~1/sec/chat, so this needs care; deferred from v0.2.

## Credits

This plugin is a fork of and direct successor to Anthropic's official `telegram` plugin (Apache-2.0). The streaming and reasoning-lane patterns in the v0.2 roadmap are inspired by [openclaw](https://github.com/openclaw/openclaw)'s telegram extension.

## License

Apache-2.0. See [LICENSE](./LICENSE).

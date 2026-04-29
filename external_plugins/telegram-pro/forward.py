#!/usr/bin/env python3
"""
forward.py — claude-telegram-pro's transcript bridge.

Wires PostToolUse + Stop hooks to the plugin's outbound state. Two jobs:

  1. Surface the assistant's thinking. <think>/<thinking>/<thought>
     blocks are split out of the transcript and routed to a separate
     "🧠 Reasoning:" Telegram message that's edited in place as the
     block grows over the turn. The user sees thought process land
     live, not just the final answer.

  2. Forward final assistant text — but only when the model didn't
     already use the plugin's reply tool. If reply was used, the user
     already got the intended message; the transcript text is
     internal commentary and is suppressed.

Wire in ~/.claude/settings.json:
    {
      "hooks": {
        "PostToolUse": [
          { "hooks": [{ "type": "command",
                        "command": "python3 ${CLAUDE_PLUGIN_ROOT}/forward.py" }] }
        ],
        "Stop": [
          { "hooks": [{ "type": "command",
                        "command": "python3 ${CLAUDE_PLUGIN_ROOT}/forward.py" }] }
        ]
      }
    }

The /telegram:configure skill writes this for you.
"""
import json
import os
import re
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path

HOME = Path.home()
ENV_FILE = HOME / ".claude/channels/telegram/.env"
ACCESS_FILE = HOME / ".claude/channels/telegram/access.json"
STATE_DIR = HOME / ".claude/channels/telegram/forward-state"
LOG_FILE = STATE_DIR / "forward.log"

CHANNEL_RE = re.compile(
    r'<channel\s+source="plugin:[a-z0-9_-]*telegram[a-z0-9_-]*:telegram"'
    r'[^>]*?chat_id="(?P<chat_id>\d+)"'
    r'(?:[^>]*?message_id="(?P<message_id>\d+)")?',
    re.DOTALL,
)

# Match <think>, <thinking>, <thought>, <antthinking> — open and close tags.
THINK_TAG_RE = re.compile(r"<\s*(/?)\s*(think(?:ing)?|thought|antthinking)\b[^<>]*>", re.IGNORECASE)

REASONING_HEADER = "🧠 Reasoning:\n"
TELEGRAM_TEXT_LIMIT = 4000


def log(msg):
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a") as f:
            f.write(msg.rstrip() + "\n")
    except Exception:
        pass


def load_token():
    try:
        for line in ENV_FILE.read_text().splitlines():
            m = re.match(r"^TELEGRAM_BOT_TOKEN=(.*)$", line.strip())
            if m:
                return m.group(1)
    except Exception:
        return None
    return None


def load_allowed_chats():
    try:
        data = json.loads(ACCESS_FILE.read_text())
        allowed = set(data.get("allowFrom") or [])
        allowed.update((data.get("groups") or {}).keys())
        return allowed
    except Exception:
        return set()


def chunk(text, limit=TELEGRAM_TEXT_LIMIT):
    out = []
    rest = text
    while len(rest) > limit:
        cut = rest.rfind("\n\n", 0, limit)
        if cut < limit // 2:
            cut = rest.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = rest.rfind(" ", 0, limit)
        if cut <= 0:
            cut = limit
        out.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    if rest:
        out.append(rest)
    return out


def telegram_post(token, method, params):
    body = json.dumps(params).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def send_message(token, chat_id, text):
    return telegram_post(token, "sendMessage", {
        "chat_id": chat_id,
        "text": text,
        "disable_notification": False,
    })


def edit_message(token, chat_id, message_id, text):
    try:
        return telegram_post(token, "editMessageText", {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
        })
    except urllib.error.HTTPError as e:
        if e.code == 400:
            # "message is not modified" or message gone. Treat as success-ish.
            return None
        raise


def split_think_blocks(text):
    """Return (thinking_text, visible_text). Thinking text concatenates the
    contents of every <think>/<thinking>/<thought>/<antthinking> block in
    order. Visible text is everything outside those blocks. Simple toggle
    semantics — Claude doesn't emit nested think blocks, so a nested-looking
    case is treated as the inner tags being literal content of the outer."""
    if not text:
        return "", ""
    thinking = []
    visible = []
    pos = 0
    in_think = False
    block_start = 0
    for m in THINK_TAG_RE.finditer(text):
        is_close = m.group(1) == "/"
        idx = m.start()
        if not in_think and not is_close:
            visible.append(text[pos:idx])
            in_think = True
            block_start = m.end()
        elif in_think and is_close:
            thinking.append(text[block_start:idx])
            in_think = False
        elif not in_think and is_close:
            # Stray close tag — drop the tag itself; keep the surrounding text.
            visible.append(text[pos:idx])
        # else: nested open while already open — leave the tag literal in the
        # current think-block content (no pos advance to keep block_start
        # spanning).
        pos = m.end()
    if in_think:
        thinking.append(text[block_start:])
    else:
        visible.append(text[pos:])
    return (
        "\n\n".join(s.strip() for s in thinking if s.strip()),
        "\n\n".join(s.strip() for s in visible if s.strip()),
    )


def extract_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for c in content:
            if isinstance(c, dict) and c.get("type") == "text":
                parts.append(c.get("text", ""))
        return "".join(parts)
    return ""


def read_rows(transcript_path):
    out = []
    with open(transcript_path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except Exception:
                continue
    return out


def find_user_idx(rows):
    """Return index of the most recent user message that came in via the
    Telegram channel, plus the chat_id and message_id parsed out of the tag."""
    for i in range(len(rows) - 1, -1, -1):
        r = rows[i]
        if r.get("type") != "user":
            continue
        text = extract_text(r.get("message", {}).get("content", ""))
        m = CHANNEL_RE.search(text)
        if m:
            return i, m.group("chat_id"), m.group("message_id")
    return None, None, None


def find_uuid_row(rows, target_uuid):
    if not target_uuid:
        return -1
    for i, r in enumerate(rows):
        if r.get("uuid") == target_uuid:
            return i
    return -1


def collect_new_blocks(rows, start_after_idx):
    """Walk rows[start_after_idx+1:], collect raw text blocks from assistant
    rows. Returns (combined_text, last_uuid, replied_via_tool)."""
    texts = []
    last_uuid = None
    replied_via_tool = False
    for r in rows[start_after_idx + 1:]:
        if r.get("type") != "assistant":
            continue
        emitted_text = False
        for c in r.get("message", {}).get("content", []) or []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "text":
                t = c.get("text") or ""
                if t.strip():
                    texts.append(t)
                    emitted_text = True
            elif c.get("type") == "tool_use":
                name = c.get("name") or ""
                # Match the plugin's reply tool by canonical name or by suffix
                # so this stays correct across plugin namespaces (telegram /
                # claude-telegram-pro / etc).
                if name.endswith("__telegram__reply") or name == "mcp__plugin_telegram_telegram__reply":
                    replied_via_tool = True
        if emitted_text:
            last_uuid = r.get("uuid", last_uuid)
    combined = "\n\n".join(texts)
    return combined, last_uuid, replied_via_tool


def load_state(state_file):
    try:
        return json.loads(state_file.read_text())
    except Exception:
        return {}


def save_state(state_file, state):
    tmp = state_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    os.replace(tmp, state_file)


def main():
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except Exception as e:
        log(f"bad payload: {e}: {raw[:200]!r}")
        return

    session_id = payload.get("session_id", "unknown")
    event = payload.get("hook_event_name") or payload.get("event") or "unknown"
    log(f"FIRED event={event} session={session_id[:8]} stop_hook_active={payload.get('stop_hook_active')}")

    if event == "Stop" and payload.get("stop_hook_active"):
        return

    transcript_path = payload.get("transcript_path")
    if not transcript_path or not Path(transcript_path).is_file():
        log(f"  no transcript: {transcript_path!r}")
        return

    token = load_token()
    if not token:
        log("no TELEGRAM_BOT_TOKEN")
        return

    rows = read_rows(transcript_path)
    last_user_idx, chat_id, _msg_id = find_user_idx(rows)
    if last_user_idx is None or not chat_id:
        log("  no telegram channel tag in any prior user msg")
        return

    allowed = load_allowed_chats()
    if allowed and chat_id not in allowed:
        log(f"  chat {chat_id} not in allowFrom — skipping")
        return

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state_file = STATE_DIR / f"forward_{session_id}.json"
    prev_state = load_state(state_file)
    prev_shipped_uuid = prev_state.get("last_shipped_uuid")
    # turn-scoped reasoning message — keyed by user_idx so a new turn starts
    # a new reasoning message
    reasoning_msg_id = prev_state.get("reasoning_msg_id")
    reasoning_for_user_idx = prev_state.get("reasoning_for_user_idx")
    reasoning_text = prev_state.get("reasoning_text") or ""
    if reasoning_for_user_idx != last_user_idx:
        reasoning_msg_id = None
        reasoning_text = ""

    start_after = find_uuid_row(rows, prev_shipped_uuid)
    if start_after < last_user_idx:
        start_after = last_user_idx

    combined, last_uuid, replied_via_tool = collect_new_blocks(rows, start_after)

    # Brief stability wait for transcript flushes (Stop fires before final write).
    waited = 0.0
    prev_sig = (len(rows), len(combined))
    stable_ticks = 0
    while waited < (5.0 if event == "Stop" else 1.0):
        time.sleep(0.25)
        waited += 0.25
        rows = read_rows(transcript_path)
        new_idx, new_chat, _ = find_user_idx(rows)
        if new_idx is not None:
            last_user_idx, chat_id = new_idx, new_chat
        start_after = find_uuid_row(rows, prev_shipped_uuid)
        if start_after < last_user_idx:
            start_after = last_user_idx
        combined, last_uuid, replied_via_tool = collect_new_blocks(rows, start_after)
        sig = (len(rows), len(combined))
        if sig == prev_sig and combined:
            stable_ticks += 1
            if stable_ticks >= 2:
                break
        else:
            stable_ticks = 0
            prev_sig = sig
    if waited:
        log(f"  waited {waited:.2f}s; combined={len(combined)}b replied={replied_via_tool}")

    new_state = dict(prev_state)
    new_state["chat_id"] = chat_id
    new_state["last_event"] = event
    new_state["ts"] = int(time.time())

    # Split think blocks out of the combined transcript text. Reasoning gets
    # its own message; visible text follows the suppress-on-reply rule.
    thinking, visible = split_think_blocks(combined)

    # Update or create the reasoning message.
    if thinking and thinking != reasoning_text:
        body = REASONING_HEADER + thinking
        if len(body) > TELEGRAM_TEXT_LIMIT:
            body = REASONING_HEADER + thinking[-(TELEGRAM_TEXT_LIMIT - len(REASONING_HEADER) - 4):] + "…"
        try:
            if reasoning_msg_id:
                edit_message(token, chat_id, reasoning_msg_id, body)
                log(f"  edited reasoning msg {reasoning_msg_id} ({len(thinking)}b)")
            else:
                resp = send_message(token, chat_id, body)
                reasoning_msg_id = resp.get("result", {}).get("message_id")
                log(f"  sent reasoning msg {reasoning_msg_id} ({len(thinking)}b)")
            reasoning_text = thinking
        except Exception as e:
            log(f"  reasoning send/edit failed: {e}")

    new_state["reasoning_msg_id"] = reasoning_msg_id
    new_state["reasoning_for_user_idx"] = last_user_idx
    new_state["reasoning_text"] = reasoning_text

    if replied_via_tool:
        log(f"  replied via tool — suppressing visible text ({len(visible)}b)")
        if last_uuid:
            new_state["last_shipped_uuid"] = last_uuid
            new_state["suppressed"] = True
        save_state(state_file, new_state)
        return

    if not visible.strip():
        log("  no visible text to forward")
        save_state(state_file, new_state)
        return

    parts = chunk(visible)
    sent_ids = []
    try:
        for part in parts:
            resp = send_message(token, chat_id, part)
            sent_ids.append(resp.get("result", {}).get("message_id"))
    except Exception as e:
        log(f"  send failed after {len(sent_ids)}/{len(parts)}: {e}")
        save_state(state_file, new_state)
        return

    new_state["last_shipped_uuid"] = last_uuid
    new_state["suppressed"] = False
    save_state(state_file, new_state)
    log(f"  forwarded {len(parts)} chunk(s) to chat {chat_id} (ids: {sent_ids})")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(f"unhandled: {e}")

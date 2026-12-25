#!/usr/bin/env python3
"""Send a Markdown/text report to Telegram, split into message-sized parts.

The bot token and chat ID are read from environment variables so secrets are
never stored in files:
    TELEGRAM_BOT_TOKEN=123456:ABC...  TELEGRAM_CHAT_ID=123456789
    python3 send_telegram.py tech-news-digest-2026-01-15.md

Use --dry-run to preview the split messages without contacting Telegram.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

TELEGRAM_API = "https://api.telegram.org"
MAX_MESSAGE_LEN = 4000  # Telegram's limit is 4096; keep a safety margin.
TOKEN_RE = re.compile(r"^\d+:[A-Za-z0-9_-]{20,}$")


def log(message: str) -> None:
    sys.stderr.write(message + "\n")


def split_message(text: str, limit: int = MAX_MESSAGE_LEN) -> list[str]:
    """Split text on paragraph/sentence/word boundaries into parts <= limit."""
    text = text.strip()
    if not text:
        return []
    blocks = re.split(r"\n\s*\n", text)
    parts: list[str] = []
    current = ""

    def flush() -> None:
        nonlocal current
        if current.strip():
            parts.append(current.strip())
        current = ""

    for block in blocks:
        block = block.strip()
        if not block:
            continue
        if len(block) <= limit:
            candidate = f"{current}\n\n{block}" if current else block
            if len(candidate) <= limit:
                current = candidate
                continue
            flush()
            current = block
            continue
        # A single block is longer than limit: split it on line or word boundaries.
        flush()
        remaining = block
        while len(remaining) > limit:
            window = remaining[:limit]
            cut = window.rfind("\n")
            if cut < limit // 2:
                cut = window.rfind(" ")
            if cut < limit // 2:
                cut = limit
            parts.append(remaining[:cut].strip())
            remaining = remaining[cut:].strip()
        current = remaining
    flush()
    return parts


def send_part(token: str, chat_id: str, text: str) -> bool:
    """Send one plain-text message via the Telegram Bot API."""
    url = f"{TELEGRAM_API}/bot{token}/sendMessage"
    payload = json.dumps(
        {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": False,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:300]
        log(f"[error] Telegram HTTP {exc.code}: {body}")
        return False
    except (urllib.error.URLError, OSError, ValueError) as exc:
        log(f"[error] Telegram request failed: {type(exc).__name__}: {exc}")
        return False
    if not data.get("ok"):
        log(f"[error] Telegram rejected the message: {data.get('description', data)}")
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Send a report file to Telegram.")
    parser.add_argument("file", help="Path to a Markdown or text report file.")
    parser.add_argument("--dry-run", action="store_true", help="Show message parts without sending.")
    parser.add_argument("--delay", type=float, default=1.0, help="Seconds to wait between parts.")
    args = parser.parse_args(argv)

    try:
        with open(args.file, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError as exc:
        log(f"[error] could not read {args.file}: {exc}")
        return 1

    parts = split_message(text)
    if not parts:
        log("[error] the report file is empty")
        return 1

    if args.dry_run:
        for index, part in enumerate(parts, 1):
            print(f"--- part {index}/{len(parts)} ({len(part)} chars) ---")
            print(part)
        log(f"[info] dry run: {len(parts)} message part(s), nothing sent")
        return 0

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        log("[error] set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID environment variables first")
        return 2
    if not TOKEN_RE.match(token):
        log("[error] TELEGRAM_BOT_TOKEN does not look like a Telegram bot token")
        return 2

    sent = 0
    for index, part in enumerate(parts, 1):
        if send_part(token, chat_id, part):
            sent += 1
            log(f"[info] sent part {index}/{len(parts)}")
        else:
            log(f"[warn] part {index}/{len(parts)} failed")
        if index < len(parts):
            time.sleep(max(args.delay, 0))
    log(f"[info] done: {sent}/{len(parts)} part(s) sent")
    return 0 if sent == len(parts) else 1


if __name__ == "__main__":
    raise SystemExit(main())

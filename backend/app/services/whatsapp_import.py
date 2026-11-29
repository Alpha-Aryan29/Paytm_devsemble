"""Deterministic WhatsApp chat-export parser (no LLM).

Handles both export formats:
  Android: "24/11/26, 10:14 am - Neha: message"
  iPhone : "[24/11/26, 10:14:03 AM] Neha: message"
Multi-line messages are joined; system lines, media placeholders and deleted messages are skipped.
Sender names are NOT stored: only the message text becomes a demand signal.
"""

import re
from dataclasses import dataclass
from typing import List, Optional

MAX_MESSAGES = 500
MAX_MESSAGE_CHARS = 1000

_SPACES = "[\\s  ]"
_TIME = rf"\d{{1,2}}:\d{{2}}(?::\d{{2}})?(?:{_SPACES}?[aApP]\.?[mM]\.?)?"
_DATE = r"\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}"
ANDROID = re.compile(rf"^({_DATE}),?{_SPACES}+({_TIME}){_SPACES}*-{_SPACES}+(.*)$")
IOS = re.compile(rf"^‎?\[({_DATE}),?{_SPACES}+({_TIME})\]{_SPACES}+(.*)$")
SENDER = re.compile(r"^([^:]{1,60}):\s?(.*)$", re.S)

SKIP_PATTERNS = [
    "<media omitted>", "image omitted", "video omitted", "audio omitted", "sticker omitted",
    "document omitted", "gif omitted", "this message was deleted", "you deleted this message",
    "messages and calls are end-to-end encrypted", "<this message was edited>", "null",
]


@dataclass
class ChatMessage:
    date: str
    time: str
    sender: Optional[str]
    text: str


def _is_skippable(text: str) -> bool:
    t = text.strip().lower()
    if len(t) < 2 or not re.search(r"[a-zऀ-ॿ]", t):
        return True
    return any(p == t or (p.startswith("<") and p in t) or t.startswith(p) for p in SKIP_PATTERNS)


def parse_whatsapp_export(raw: str) -> List[ChatMessage]:
    """Parse an exported chat into user messages (system lines removed)."""
    messages: List[ChatMessage] = []
    current: Optional[ChatMessage] = None

    for line in raw.replace("\r\n", "\n").split("\n"):
        line = line.lstrip("﻿")
        m = ANDROID.match(line) or IOS.match(line)
        if m:
            if current:
                messages.append(current)
            date, time, rest = m.group(1), m.group(2), m.group(3)
            s = SENDER.match(rest)
            # A line without "Sender:" is a system notice (encryption banner, "X added Y", ...).
            current = ChatMessage(date, time, s.group(1).strip(), s.group(2)) if s else ChatMessage(date, time, None, rest)
        elif current and line.strip():
            current.text += " " + line.strip()  # continuation of a multi-line message
    if current:
        messages.append(current)

    out = []
    for msg in messages:
        # iPhone exports sprinkle invisible direction marks (e.g. before "image omitted").
        msg.text = re.sub(r"[‎‏‪-‮]", "", msg.text)
        msg.text = re.sub(r"\s+", " ", msg.text).strip()[:MAX_MESSAGE_CHARS]
        if msg.sender is None or _is_skippable(msg.text):
            continue
        out.append(msg)
        if len(out) >= MAX_MESSAGES:
            break
    return out

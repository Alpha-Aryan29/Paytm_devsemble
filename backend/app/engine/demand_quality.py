"""How many different customers asked, not just how many messages (pure, deterministic).

One loud customer sending ten messages must not look like ten customers. Senders are never
stored as names or numbers: only a per-merchant SHA-256 hash, so the same person can be counted
once without keeping who they are.
"""

import hashlib
import re
from dataclasses import dataclass
from typing import Iterable, Optional

# Every REPEAT_WEIGHT extra messages from people already counted add one to the ranking count.
REPEAT_WEIGHT = 5


def normalize_sender(sender: str) -> str:
    """Phone numbers -> last 10 digits; names -> lower-case, single-spaced."""
    s = (sender or "").strip()
    digits = re.sub(r"\D", "", s)
    if len(digits) >= 10 and not re.search(r"[A-Za-z]", s):
        return digits[-10:]
    return re.sub(r"\s+", " ", s).lower()


def sender_hash(merchant_id: int, sender: str) -> Optional[str]:
    norm = normalize_sender(sender)
    if not norm:
        return None
    return hashlib.sha256(f"{merchant_id}:{norm}".encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class DemandQuality:
    total_mentions: int
    unique_requesters: int
    repeat_mentions: int

    @property
    def effective_signal_count(self) -> int:
        """Signal count used for ranking: unique people, plus a little credit for repeats."""
        return self.unique_requesters + self.repeat_mentions // REPEAT_WEIGHT


def demand_quality(sender_hashes: Iterable[Optional[str]]) -> DemandQuality:
    """Signals without a sender (CSV, voice notes) each count as their own requester."""
    hashes = list(sender_hashes)
    known = {h for h in hashes if h}
    anonymous = sum(1 for h in hashes if not h)
    unique = len(known) + anonymous
    return DemandQuality(total_mentions=len(hashes), unique_requesters=unique, repeat_mentions=len(hashes) - unique)

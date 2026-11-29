"""Deterministic bulk product list parser (no floats for money)."""

import re
from dataclasses import dataclass
from typing import List


@dataclass
class ParsedProduct:
    name: str
    unit_label: str
    price_paise: int
    mrp_paise: int
    stock_qty: int
    emoji: str


_CATEGORY_EMOJI = {
    "dairy": "🥛",
    "milk": "🥛",
    "paneer": "🧀",
    "bread": "🍞",
    "fruits": "🍎",
    "veg": "🥬",
    "snacks": "🍿",
    "beverages": "🥤",
    "stationery": "📓",
    "print": "🖨️",
    "bakery": "🥐",
}

_UNIT_RE = re.compile(r"\b(\d+(?:\.\d+)?\s*(?:ml|l|ltr|kg|g|gm|pcs?|pack|sheets?))\b", re.I)
_PRICE_RE = re.compile(r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d{1,2})?)\s*$", re.I)
_STOCK_RE = re.compile(r"\bstock\s*[:=]?\s*(\d+)\b", re.I)


def _rupees_str_to_paise(val: str) -> int:
    """Convert decimal rupee string to exact integer paise without float math."""
    parts = val.strip().split(".", 1)
    rupees = int(parts[0] or "0")
    paise = int((parts[1] + "00")[:2]) if len(parts) == 2 else 0
    return rupees * 100 + paise


def guess_emoji(name: str, default_category: str = "") -> str:
    low = f"{name} {default_category}".lower()
    for key, emoji in _CATEGORY_EMOJI.items():
        if key in low:
            return emoji
    return "🛍️"


def parse_bulk_products(raw_text: str, default_category: str = "Groceries") -> List[ParsedProduct]:
    """Parse pasted lines like 'Amul Milk 500ml - ₹28, stock 20' into ParsedProduct items."""
    out: List[ParsedProduct] = []
    for raw_line in raw_text.replace("\r\n", "\n").split("\n"):
        line = raw_line.strip(" \t•-*")
        if not line:
            continue

        stock_qty = 20
        sm = _STOCK_RE.search(line)
        if sm:
            stock_qty = max(0, min(10000, int(sm.group(1))))
            line = (line[: sm.start()] + line[sm.end() :]).strip(" ,;-")

        pm = _PRICE_RE.search(line)
        if not pm:
            continue
        price_paise = _rupees_str_to_paise(pm.group(1))
        if price_paise <= 0:
            continue

        rest = line[: pm.start()].strip(" ,;-|:\t")
        if not rest:
            continue

        unit_label = "1 unit"
        um = _UNIT_RE.search(rest)
        if um:
            unit_label = re.sub(r"\s+", " ", um.group(1)).strip()
            rest = (rest[: um.start()] + rest[um.end() :]).strip(" ,;-()")

        if not rest:
            continue

        out.append(
            ParsedProduct(
                name=rest[:200],
                unit_label=unit_label[:60],
                price_paise=price_paise,
                mrp_paise=price_paise,
                stock_qty=stock_qty,
                emoji=guess_emoji(rest, default_category),
            )
        )
    return out

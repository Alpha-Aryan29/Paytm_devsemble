"""HTTP sync bridge between Mitra_Local (:8001) and Paytm_devsemble (:8000).

Degrades gracefully whenever Paytm_devsemble is offline or unreachable.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Shop


def _client() -> httpx.Client:
    return httpx.Client(base_url=settings.MITRA_API_BASE.rstrip("/"), timeout=3.0)


def fetch_mitra_status() -> Dict[str, Any]:
    try:
        with _client() as client:
            r = client.get("/health")
            r.raise_for_status()
            data = r.json()
            return {
                "mitra_online": True,
                "mitra_base_url": settings.MITRA_API_BASE,
                "env": data.get("env", "MOCK"),
                "app": data.get("app", "Paytm Mitra"),
            }
    except Exception as exc:
        return {
            "mitra_online": False,
            "mitra_base_url": settings.MITRA_API_BASE,
            "env": settings.ENV,
            "error": str(exc),
        }


def fetch_mitra_drops(db: Session) -> Dict[str, Any]:
    """Pull active pre-order campaigns from Paytm_devsemble for linked shops."""
    linked_shops = db.query(Shop).all()
    by_merchant: Dict[int, Shop] = {}
    by_slug: Dict[str, Shop] = {}
    merchant_ids = {1}
    slugs = {"college-fest-tshirts"}

    for s in linked_shops:
        if s.mitra_merchant_id:
            merchant_ids.add(s.mitra_merchant_id)
            by_merchant.setdefault(s.mitra_merchant_id, s)
        if s.mitra_campaign_slug:
            slugs.add(s.mitra_campaign_slug)
            by_slug.setdefault(s.mitra_campaign_slug, s)

    drops: List[Dict[str, Any]] = []
    seen_slugs = set()

    try:
        with _client() as client:
            # 1. Discover any campaigns owned by linked merchants
            discovered: List[Tuple[str, Optional[int]]] = []
            for mid in sorted(merchant_ids):
                try:
                    resp = client.get("/api/campaigns", headers={"X-Merchant-Id": str(mid)})
                    if resp.status_code == 200:
                        for c in resp.json():
                            slug = c.get("slug")
                            if slug and c.get("state") in ("VALIDATING", "READY", "APPROVED"):
                                discovered.append((slug, mid))
                except httpx.HTTPError:
                    pass

            for slug in sorted(slugs):
                discovered.append((slug, by_slug[slug].mitra_merchant_id if slug in by_slug else 1))

            # 2. Fetch public storefront payloads (respecting Hard Rule #4: public fields only)
            for slug, mid in discovered:
                if slug in seen_slugs:
                    continue
                pub = client.get(f"/public/campaigns/{slug}")
                if pub.status_code != 200:
                    continue
                seen_slugs.add(slug)
                payload = pub.json()
                local_shop = by_slug.get(slug) or (by_merchant.get(mid) if mid else None)
                payload["local_shop_id"] = local_shop.id if local_shop else None
                payload["local_shop_name"] = local_shop.name if local_shop else payload.get("merchant_name")
                payload["local_locality"] = local_shop.locality if local_shop else "Lodha Heaven · Nearby"
                payload["mitra_merchant_id"] = mid
                drops.append(payload)

        return {"mitra_online": True, "drops": drops}
    except Exception as exc:
        return {"mitra_online": False, "drops": [], "note": f"Mitra sync offline ({exc})"}


def reserve_mitra_drop(slug: str, body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    with _client() as client:
        resp = client.post(f"/public/campaigns/{slug}/reservations", json=body)
        return resp.status_code, resp.json()


def pay_mitra_drop(slug: str, voucher_code: str, event_id: str) -> Tuple[int, Dict[str, Any]]:
    with _client() as client:
        resp = client.post(
            f"/public/campaigns/{slug}/reservations/{voucher_code}/pay",
            json={"event_id": event_id},
        )
        return resp.status_code, resp.json()


def push_demand_to_mitra(query_text: str, locality: str, customer_name: str, merchant_id: int = 1) -> Tuple[bool, str]:
    """Push an unmet customer search into Paytm_devsemble X-RAY via its WhatsApp import endpoint."""
    now = datetime.now()
    stamp = now.strftime("%d/%m/%y, %I:%M %p").lower()
    # Format matches Android WhatsApp parser in Paytm_devsemble/backend/app/services/whatsapp_import.py
    sender = f"Lodha Heaven ({customer_name})"[:50]
    chat_text = f"{stamp} - {sender}: Need {query_text.strip()} in {locality}"

    try:
        with _client() as client:
            resp = client.post(
                "/api/opportunities/import/whatsapp",
                headers={"X-Merchant-Id": str(merchant_id)},
                json={"merchant_id": merchant_id, "text": chat_text},
            )
            if resp.status_code == 200:
                data = resp.json()
                created_count = len(data.get("created", []))
                if created_count > 0:
                    return True, f"Synced to Paytm Mitra X-RAY (merchant #{merchant_id}) as {created_count} signal."
                return True, f"Already present in Paytm Mitra X-RAY (merchant #{merchant_id})."
            return False, f"Mitra returned HTTP {resp.status_code}"
    except Exception as exc:
        return False, f"Saved locally; Mitra X-RAY offline ({exc})"

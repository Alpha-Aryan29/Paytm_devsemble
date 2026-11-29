"""MITRA Campaign AI Copy & SKU Generator.

Hard Rule #2: LLM may only extract/generate text. It must NEVER compute prices, break-even,
readiness, or approve launch/payment.
"""

import json
import logging
import re
from typing import Dict, Optional
import httpx
from pydantic import BaseModel, Field

from app.config import settings

logger = logging.getLogger(__name__)


class CampaignCopy(BaseModel):
    sku: str = Field(description="Unique SKU identifier code, e.g. TSH-COLL-2026")
    description: str = Field(description="Clean customer-facing product description")
    marketing_copy: str = Field(description="High-converting marketing headline and body for social/storefront")
    terms: str = Field(description="Clear terms of reservation, redemption deadline, and sizing policy")


def fallback_copy_generator(title: str, product_category: str, item_name: str) -> CampaignCopy:
    """Deterministic fallback copy generator when Gemini API is unavailable or in MOCK env."""
    clean_cat = product_category.upper().replace("-", "_")[:4]
    sku = f"{clean_cat}-FEST-2026"

    description = (
        f"Premium 100% bio-wash combed cotton {item_name.lower()} with high-definition DTF/screen printing. "
        f"Customized for college fests, societies, clubs, and farewell batches with durable color fastness."
    )

    marketing_copy = (
        f"🔥 Flash Pre-Order: Get your official {title} at exclusive group rates! "
        f"Reserve your piece with just a token deposit before the batch closes."
    )

    terms = (
        "1. Reservation deposit confirms your order slot and locks the group discount price.\n"
        "2. Balance payment due upon in-store pickup or dispatch.\n"
        "3. Standard sizes (S, M, L, XL, XXL) confirmed prior to printing.\n"
        "4. Non-refundable after production cutoff."
    )

    return CampaignCopy(
        sku=sku,
        description=description,
        marketing_copy=marketing_copy,
        terms=terms,
    )


def generate_campaign_copy(
    title: str,
    product_category: str,
    item_name: str,
    demand_summary: Optional[str] = None,
) -> CampaignCopy:
    """Generate marketing copy, SKU, and terms for a draft campaign.

    Uses Gemini if available and not in MOCK, otherwise uses deterministic template.
    """
    if not settings.GEMINI_API_KEY or settings.ENV == "MOCK":
        return fallback_copy_generator(title, product_category, item_name)

    prompt = f"""You are an expert marketing copywriter for local merchant print shops in India.
Generate marketing copy, SKU, product description, and terms for this custom merchandise flash campaign.

Campaign Title: {title}
Product Category: {product_category}
Item Name: {item_name}
Demand Context: {demand_summary or 'College fest and club bulk apparel pre-orders'}

Return ONLY valid JSON matching this schema:
{{
  "sku": "<short uppercase alphanumeric SKU code, e.g. TSH-FEST-2026>",
  "description": "<detailed product description mentioning fabric, quality, and durability>",
  "marketing_copy": "<catchy, energetic 2-sentence offer pitch highlighting group pricing and exclusivity>",
  "terms": "<numbered list of 3-4 clear terms regarding voucher deposit, sizing, and redemption>"
}}
"""
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4},
        }
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            raw_text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            parsed = json.loads(raw_text)
            return CampaignCopy(**parsed)
    except Exception as e:
        logger.warning("Gemini copy generation failed (%s), using fallback", e)
        return fallback_copy_generator(title, product_category, item_name)

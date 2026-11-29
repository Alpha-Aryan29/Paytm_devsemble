from typing import Optional
from pydantic import BaseModel, Field


class EnquiryExtraction(BaseModel):
    intent: str = Field(description="Detected customer intent, e.g. bulk_tshirt_order, fest_merchandise, inquiry, noise")
    item: Optional[str] = Field(default=None, description="Standardized item type, e.g. t_shirt, hoodie, mug, or null")
    quantity: Optional[int] = Field(default=None, description="Detected order quantity integer, or null")
    is_buying_intent: bool = Field(description="True if customer has explicit buying/ordering intent")
    confidence: float = Field(ge=0.0, le=1.0, description="Confidence score from 0.0 to 1.0")


class CachedExtraction(BaseModel):
    text_hash: str
    extraction: EnquiryExtraction
    source: str  # "gemini" or "fallback_keyword"

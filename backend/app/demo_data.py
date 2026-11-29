"""Canonical demo state for Paytm Mitra (Sharma Print Studio).

Reference numbers this state must reproduce (asserted in tests/test_demo_data.py):
  price ₹499, variable cost ₹220, fixed cost ₹5,000  -> contribution ₹279/unit
  break-even 18 units, +20% buffer -> 22 units
  capacity 50/day x 1 production day = 50 units
  58 units reserved at reset; the live demo's 2-shirt booking (₹998) makes 60
  -> capacity gate BLOCKED (60 > 50); extend deadline to 2 days -> all gates pass
  60 fulfilled -> net contribution ₹11,740

Second campaign (working-capital beat, FEATURE_WORKING_CAPITAL):
  Winter Hoodie ₹899, variable ₹450, fixed ₹8,000 -> target 22; 40 units paid
  cash needed ₹8,000 + 40 x ₹450 = ₹26,000 vs ₹20,000 budget -> short ₹6,000
  paid pipeline 40 x ₹899 = ₹35,960; 35% limit ₹12,586 -> demo advance of ₹6,000 offered
"""

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.ai.discover import discover_opportunities
from app.engine.ranking import rank_and_validate_opportunities
from app.models.entities import (
    Campaign,
    DemandSignal,
    Merchant,
    Opportunity,
    PaymentEvent,
    Reservation,
    hash_password,
)

ROOT_DIR = Path(__file__).resolve().parents[2]
ENQUIRIES_CSV = ROOT_DIR / "data" / "enquiries.csv"

DEMO_EMAIL = "sharma@printstudio.com"
DEMO_PASSWORD = "sharma123"
DEMO_SLUG = "college-fest-tshirts"

PRICE_PAISE = 49_900
VARIABLE_COST_PAISE = 22_000
FIXED_COST_PAISE = 500_000
ADVANCE_TOKEN_PAISE = 5_000
CAPACITY_PER_DAY = 50
BUDGET_PAISE = 2_000_000
SEED_RESERVED_UNITS = 58

HOODIE_SLUG = "winter-hoodie-preorder"
HOODIE_PRICE_PAISE = 89_900
HOODIE_COST_PAISE = 45_000
HOODIE_FIXED_PAISE = 800_000
HOODIE_PAID_UNITS = 40  # 20 bookings x 2

# Seed bookings: (name, units). Sums to SEED_RESERVED_UNITS. Mix of single and group orders.
SEED_BOOKINGS = (
    [("CSE Final Year (class rep: Aman)", 12), ("Robotics Club", 8), ("NSS Volunteers", 6)]
    + [(f"Student {i:02d}", 2) for i in range(1, 9)]
    + [(f"Student {i:02d}", 1) for i in range(9, 25)]
)
assert sum(u for _, u in SEED_BOOKINGS) == SEED_RESERVED_UNITS

# Seed size mix: S 10, M 18, L 20, XL 10 (= 58). The live demo booking of 2 x M makes it
# S 10 / M 20 / L 20 / XL 10 = 60, the supplier order shown in the pitch.
SEED_SIZE_COUNTS = {"S": 10, "M": 18, "L": 20, "XL": 10}
assert sum(SEED_SIZE_COUNTS.values()) == SEED_RESERVED_UNITS
GROUP_MEMBERS = ["Aman", "Priya", "Rahul", "Sneha", "Vikram", "Ananya", "Karan", "Isha",
                 "Rohan", "Meera", "Arjun", "Divya"]


def _size_pool() -> list:
    """Deterministic interleaved size sequence with exactly SEED_SIZE_COUNTS."""
    left = dict(SEED_SIZE_COUNTS)
    pattern = ["M", "L", "S", "L", "M", "XL"]
    out = []
    while len(out) < SEED_RESERVED_UNITS:
        for size in pattern:
            if left[size] > 0:
                out.append(size)
                left[size] -= 1
    return out


# Stored Hindi storefront copy for the demo campaign (hand-written; numbers match the paise fields).
DEMO_COPY_HI = {
    "title": "कॉलेज फेस्ट 2026 टी-शर्ट",
    "item_name": "ब्लैक कॉटन फेस्ट टी (180 GSM)",
    "description": "100% कॉम्बेड कॉटन, 180 GSM, ब्लैक, आगे और पीछे ऑफिशियल फेस्ट प्रिंट के साथ।",
    "marketing_copy": (
        "ऑफिशियल फेस्ट टी सिर्फ ₹499 में। ₹50 का एडवांस टोकन देकर अभी अपना साइज़ रिज़र्व करें। "
        "काफ़ी ऑर्डर कन्फर्म होने पर ही छपाई शुरू होगी।"
    ),
    "terms": (
        "1. साइज़ रिज़र्व करने के लिए अभी ₹50 का एडवांस टोकन दें। बाकी पैसे पिकअप पर।\n"
        "2. बैच कन्फर्म होने पर ही छपाई शुरू होगी। अगर बैच नहीं बना, तो पूरा टोकन वापस।\n"
        "3. साइज़: S, M, L, XL, XXL।\n"
        "4. Sharma Print Studio के काउंटर पर अपना रिज़र्वेशन कोड दिखाएँ।"
    ),
}


def seed_demo(db: Session, now: Optional[datetime] = None) -> Campaign:
    """Insert the full demo state into an EMPTY schema. Returns the demo campaign."""
    now = now or datetime.now(timezone.utc)

    merchant = Merchant(
        id=1,
        name="Sharma Print Studio",
        email=DEMO_EMAIL,
        hashed_password=hash_password(DEMO_PASSWORD),
        capabilities=["printer", "design_skill", "screen_printing", "sublimation"],
        capacity_per_day=CAPACITY_PER_DAY,
        budget_paise=BUDGET_PAISE,
    )
    db.add(merchant)
    db.flush()

    # 1. Enquiries (X-RAY input)
    with open(ENQUIRIES_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            db.add(DemandSignal(
                id=int(row["id"]),
                merchant_id=merchant.id,
                source=row.get("source") or "synthetic",
                raw_text=row["raw_text"],
                category=row.get("category"),
                detected_quantity=int(row["detected_quantity"]) if row["detected_quantity"] else None,
                target_date=row.get("target_date"),
                intent_score=int(row.get("intent_score") or 0),
                status="RAW",
            ))
    db.flush()

    # 2. Opportunities via the real pipeline (deterministic fallback offline) so evidence IDs are real.
    signals = db.query(DemandSignal).filter(DemandSignal.merchant_id == merchant.id).all()
    raw, _ = discover_opportunities(signals)
    ranked = rank_and_validate_opportunities(raw, merchant, db)
    tshirt_opp = None
    for r in ranked:
        opp = Opportunity(
            merchant_id=merchant.id,
            title=r.title,
            description=r.description,
            demand_summary=r.demand_summary,
            product_category=r.product_category,
            estimated_units=r.estimated_units,
            evidence_signal_ids=r.evidence_signal_ids,
            confidence_score=r.confidence_score,
            status="IDENTIFIED",
        )
        db.add(opp)
        db.flush()
        if r.product_category == "t_shirt":
            tshirt_opp = opp
            opp.status = "CAMPAIGN_CREATED"

    # 3. Published campaign collecting reservations (VALIDATING = live storefront).
    campaign = Campaign(
        merchant_id=merchant.id,
        opportunity_id=tshirt_opp.id if tshirt_opp else None,
        title="College Fest 2026 T-Shirt",
        slug=DEMO_SLUG,
        item_name="Black Cotton Fest Tee (180 GSM)",
        sku="TSH-FEST-2026",
        description="100% combed cotton, 180 GSM, black, with the official fest print front and back.",
        marketing_copy=(
            "Official fest tee for ₹499. Reserve your size now with a ₹50 advance token. "
            "We print only once enough orders are confirmed."
        ),
        terms=(
            "1. Pay a ₹50 advance token now to reserve your size. Pay the balance at pickup.\n"
            "2. Printing starts only if the batch is confirmed. If it isn't, your token is fully refunded.\n"
            "3. Sizes S, M, L, XL, XXL.\n"
            "4. Show your reservation code at the Sharma Print Studio counter."
        ),
        version=1,
        state="VALIDATING",
        base_price_paise=69_900,
        target_price_paise=PRICE_PAISE,
        cost_price_paise=VARIABLE_COST_PAISE,
        fixed_cost_paise=FIXED_COST_PAISE,
        voucher_deposit_paise=ADVANCE_TOKEN_PAISE,
        voucher_discount_paise=0,
        min_units=18,
        max_units=80,  # storefront cap; production capacity is the merchant's 50/day
        reserved_units=SEED_RESERVED_UNITS,
        production_days=1,
        costs_verified=True,
        copy_hi=DEMO_COPY_HI,
        copy_hi_source="stored",
        starts_at=now - timedelta(days=2),
        ends_at=now + timedelta(days=5),
    )
    db.add(campaign)
    db.flush()

    # 4. Seed reservations, each with its (mock) paid advance token and sizes.
    pool = _size_pool()
    for i, (name, units) in enumerate(SEED_BOOKINGS, start=1):
        unit_sizes, pool = pool[:units], pool[units:]
        sizes = {sz: unit_sizes.count(sz) for sz in ("S", "M", "L", "XL", "XXL") if sz in unit_sizes}
        line_items = (
            [{"name": f"{GROUP_MEMBERS[k % len(GROUP_MEMBERS)]}", "size": sz} for k, sz in enumerate(unit_sizes)]
            if units >= 6 else None
        )
        res = Reservation(
            campaign_id=campaign.id,
            merchant_id=merchant.id,
            customer_name=name,
            customer_phone=f"98765{i:05d}",
            units_reserved=units,
            deposit_paid_paise=ADVANCE_TOKEN_PAISE * units,
            sizes=sizes,
            line_items=line_items,
            paid_at=now - timedelta(hours=48 - i),
            idempotency_key=f"seed-{i:03d}",
            voucher_code=f"MITRA-SEED-{i:03d}",
            status="CONFIRMED",
            consent_at=now - timedelta(hours=48 - i),
        )
        db.add(res)
        db.flush()
        db.add(PaymentEvent(
            event_id=f"EVT-MOCK-SEED-{i:03d}",
            reservation_id=res.id,
            merchant_id=merchant.id,
            amount_paise=ADVANCE_TOKEN_PAISE * units,
            currency="INR",
            status="SUCCESS",
            payment_method="UPI_MOCK",
            mock_provider_ref="DEMO_SEED",
        ))

    _seed_hoodie(db, merchant, now)

    db.commit()
    from app.database import sync_id_sequences
    sync_id_sequences(db.connection())
    db.commit()
    db.refresh(campaign)
    return campaign


def _seed_hoodie(db: Session, merchant: Merchant, now: datetime) -> Campaign:
    """Demand proven, cash short: the working-capital offer beat. Created after the t-shirt
    campaign so the t-shirt one stays first (the default selection in the app)."""
    hoodie = Campaign(
        merchant_id=merchant.id,
        title="Winter Hoodie Pre-order",
        slug=HOODIE_SLUG,
        item_name="Grey Fleece Hoodie (320 GSM)",
        sku="HOOD-WIN-2026",
        description="Brushed fleece hoodie, 320 GSM, grey, with the college crest embroidered.",
        marketing_copy="College hoodie for ₹899. Reserve with a ₹50 token; we make it once the batch is confirmed.",
        terms=(
            "1. Pay a ₹50 advance token now. Pay the balance at pickup.\n"
            "2. If the batch isn't confirmed by the deadline, your token is fully refunded."
        ),
        version=1,
        state="VALIDATING",
        base_price_paise=119_900,
        target_price_paise=HOODIE_PRICE_PAISE,
        cost_price_paise=HOODIE_COST_PAISE,
        fixed_cost_paise=HOODIE_FIXED_PAISE,
        voucher_deposit_paise=ADVANCE_TOKEN_PAISE,
        voucher_discount_paise=0,
        min_units=18,
        max_units=60,
        reserved_units=HOODIE_PAID_UNITS,
        production_days=1,
        costs_verified=True,
        starts_at=now - timedelta(days=1),
        ends_at=now + timedelta(days=6),
    )
    db.add(hoodie)
    db.flush()
    for i in range(1, HOODIE_PAID_UNITS // 2 + 1):
        res = Reservation(
            campaign_id=hoodie.id,
            merchant_id=merchant.id,
            customer_name=f"Hoodie buyer {i:02d}",
            customer_phone=f"98766{i:05d}",
            units_reserved=2,
            deposit_paid_paise=ADVANCE_TOKEN_PAISE * 2,
            sizes={"M": 1, "L": 1},
            paid_at=now - timedelta(hours=24 - i),
            idempotency_key=f"seed-hoodie-{i:03d}",
            voucher_code=f"MITRA-HOOD-{i:03d}",
            status="CONFIRMED",
            consent_at=now - timedelta(hours=24 - i),
        )
        db.add(res)
        db.flush()
        db.add(PaymentEvent(
            event_id=f"EVT-MOCK-HOOD-{i:03d}",
            reservation_id=res.id,
            merchant_id=merchant.id,
            amount_paise=ADVANCE_TOKEN_PAISE * 2,
            currency="INR",
            status="SUCCESS",
            payment_method="UPI_MOCK",
            mock_provider_ref="DEMO_SEED",
        ))
    return hoodie

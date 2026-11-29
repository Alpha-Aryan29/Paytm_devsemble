import csv
import os
import sys
from pathlib import Path

# Ensure backend root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import engine, Base, SessionLocal
from app.models.entities import (
    Merchant,
    DemandSignal,
    Campaign,
    hash_password,
)


def seed_database():
    print("1. Creating database tables if not exist...")
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        # Seed Merchant: Sharma Print Studio
        merchant_email = "sharma@printstudio.com"
        merchant = db.query(Merchant).filter(Merchant.email == merchant_email).first()

        if not merchant:
            print("2. Seeding merchant: Sharma Print Studio...")
            merchant = Merchant(
                name="Sharma Print Studio",
                email=merchant_email,
                hashed_password=hash_password("sharma123"),
                capabilities=["printer", "design_skill", "screen_printing", "sublimation"],
                capacity_per_day=50,  # 50 shirts/day-equivalent
                budget_paise=2000000,  # ₹20,000 in integer paise
            )
            db.add(merchant)
            db.commit()
            db.refresh(merchant)
            print(f"   Created Merchant ID={merchant.id}, Name='{merchant.name}', Budget=₹{merchant.budget_paise // 100:,} ({merchant.budget_paise} paise)")
        else:
            print(f"   Merchant '{merchant.name}' already exists (ID={merchant.id}).")

        # Seed Enquiries from data/enquiries.csv
        csv_candidates = [
            Path(__file__).resolve().parent.parent.parent / "data" / "enquiries.csv",
            Path("data/enquiries.csv"),
            Path("../data/enquiries.csv"),
        ]
        csv_path = next((p for p in csv_candidates if p.exists()), None)

        if csv_path:
            print(f"3. Seeding DemandSignals from {csv_path}...")
            with open(csv_path, mode="r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                seeded_count = 0
                for row in reader:
                    signal_id = int(row["id"])
                    existing = db.query(DemandSignal).filter(DemandSignal.id == signal_id).first()
                    if not existing:
                        qty = int(row["detected_quantity"]) if row["detected_quantity"] else None
                        signal = DemandSignal(
                            id=signal_id,
                            merchant_id=merchant.id,
                            source=row.get("source", "synthetic"),
                            raw_text=row["raw_text"],
                            category=row.get("category"),
                            detected_quantity=qty,
                            target_date=row.get("target_date"),
                            intent_score=int(row.get("intent_score", 0)),
                            status="RAW",
                        )
                        db.add(signal)
                        seeded_count += 1
                db.commit()
                print(f"   Seeded {seeded_count} new DemandSignals into DB.")
        else:
            print("   Warning: data/enquiries.csv not found, skipping CSV import.")

        total_signals = db.query(DemandSignal).count()
        print(f"Total DemandSignals in DB: {total_signals}")

        # Seed Sample Public Campaign: College Fest T-Shirts
        campaign_slug = "college-fest-tshirts"
        campaign = db.query(Campaign).filter(Campaign.slug == campaign_slug).first()
        if not campaign:
            print(f"4. Seeding public campaign: {campaign_slug}...")
            campaign = Campaign(
                merchant_id=merchant.id,
                title="Official College Fest 2026 Custom T-Shirt",
                slug=campaign_slug,
                item_name="Bio-Wash Combed Cotton T-Shirt",
                sku="TSH-FEST-2026",
                description=(
                    "Official fest merchandise engineered with 100% bio-wash combed cotton (180 GSM) "
                    "and high-density multi-color DTF screen printing. Fade-resistant and pre-shrunk."
                ),
                marketing_copy=(
                    "🔥 Pre-order exclusive group drop: Lock in the official Fest 2026 apparel at ₹399 instead of ₹599. "
                    "Only 50 spots allocated for this print batch!"
                ),
                terms=(
                    "1. Reservation voucher confirms your size and locks group discount price.\n"
                    "2. Reservation only. No payment taken today (MOCK).\n"
                    "3. Sizing (S, M, L, XL, XXL) confirmed prior to printing.\n"
                    "4. Show voucher code at collection counter."
                ),
                version=1,
                state="READY",
                base_price_paise=59900,
                target_price_paise=39900,
                cost_price_paise=18000,
                fixed_cost_paise=500000,
                voucher_deposit_paise=5000,
                voucher_discount_paise=20000,
                min_units=18,
                max_units=50,
                reserved_units=15,  # 35 spots left
                production_days=1,
                costs_verified=True,
            )
            db.add(campaign)
            db.commit()
            print(f"   Created Campaign: '{campaign.title}' (Slug: /c/{campaign.slug}) with 35 spots left.")
        else:
            print(f"   Campaign '{campaign.title}' already exists (Slug: /c/{campaign.slug}).")

        print("Database seed completed successfully.")

    finally:
        db.close()


if __name__ == "__main__":
    seed_database()

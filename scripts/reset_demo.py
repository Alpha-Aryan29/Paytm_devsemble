#!/usr/bin/env python3
"""Reset Paytm Mitra to a clean, known demo state.

    python scripts/reset_demo.py            # drop + reseed backend/mitra.db, then print the reference check
    python scripts/reset_demo.py --check    # only print the reference check against the current DB

The demo state lives in backend/app/demo_data.py. All numbers below come from the
deterministic engine (integer paise), never from the LLM.
"""

import argparse
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DATABASE_URL", f"sqlite:///{BACKEND_DIR / 'mitra.db'}")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")  # ₹ on Windows consoles

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.demo_data import DEMO_SLUG, seed_demo  # noqa: E402
from app.engine.readiness import evaluate_readiness, format_rupees  # noqa: E402
from app.models.entities import Campaign, Merchant, Opportunity, Reservation  # noqa: E402


def reset() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo(db)
    finally:
        db.close()
    print(f"Database reset: {engine.url}")


def check() -> None:
    db = SessionLocal()
    try:
        c = db.query(Campaign).filter_by(slug=DEMO_SLUG).one()
        m = db.get(Merchant, c.merchant_id)
        res = db.query(Reservation).filter_by(campaign_id=c.id).all()
        r = evaluate_readiness(c, res, m)
        print(f"Merchant      : {m.name}  (login {m.email} / sharma123)")
        print(f"Opportunities : {db.query(Opportunity).count()}")
        print(f"Campaign      : {c.title}  state={c.state}  storefront /c/{c.slug}")
        print(f"Economics     : price {format_rupees(c.target_price_paise)}, variable {format_rupees(c.cost_price_paise)}, "
              f"fixed {format_rupees(c.fixed_cost_paise)} -> contribution {format_rupees(r.unit_contribution_paise)}/unit")
        print(f"Targets       : break-even {r.break_even_units}, buffered target {r.buffered_target_units}")
        print(f"Reserved      : {r.confirmed_units} units, capacity {r.capacity_units}")
        for g in r.gates.values():
            print(f"  {'PASS' if g.passed else 'FAIL'}  {g.name:15s} {g.fix or g.reason}")
    finally:
        db.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--check", action="store_true", help="only print the reference check")
    args = p.parse_args()
    if not args.check:
        reset()
    check()

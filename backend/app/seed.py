"""Create tables and load the demo state if the database is empty.

To wipe and reload, use scripts/reset_demo.py instead.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.demo_data import seed_demo  # noqa: E402
from app.models.entities import Merchant  # noqa: E402


def seed_database() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(Merchant).count():
            print("Database already has data; leaving it unchanged (use scripts/reset_demo.py to reset).")
            return
        seed_demo(db)
        print("Demo data loaded.")
    finally:
        db.close()


if __name__ == "__main__":
    seed_database()

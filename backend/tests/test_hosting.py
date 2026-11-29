"""Hosted (Cloud Run) startup: an empty database is seeded with the canonical demo state."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.database as database
import app.main as main
from app.models.entities import Campaign, Merchant


def test_seed_if_empty_seeds_once(monkeypatch):
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    database.Base.metadata.create_all(bind=eng)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=eng))
    main._seed_if_empty()
    main._seed_if_empty()  # second start must not duplicate
    db = sessionmaker(bind=eng)()
    assert db.query(Merchant).count() == 1
    assert {c.slug for c in db.query(Campaign)} == {"college-fest-tshirts", "winter-hoodie-preorder"}
    db.close()

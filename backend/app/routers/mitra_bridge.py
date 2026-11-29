from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import DemandRequest
from app.schemas import DemandRequestIn, DemandRequestOut
from app.services.mitra_sync import (
    fetch_mitra_drops,
    fetch_mitra_status,
    pay_mitra_drop,
    push_demand_to_mitra,
    reserve_mitra_drop,
)

router = APIRouter(prefix="/api", tags=["Paytm Mitra Sync Bridge"])


class MitraPayIn(BaseModel):
    event_id: str


@router.get("/mitra/status")
def mitra_status():
    return fetch_mitra_status()


@router.get("/mitra/drops")
def mitra_drops(db: Session = Depends(get_db)):
    return fetch_mitra_drops(db)


@router.post("/mitra/drops/{slug}/reserve", status_code=status.HTTP_201_CREATED)
def mitra_reserve(slug: str, body: Dict[str, Any]):
    try:
        code, data = reserve_mitra_drop(slug, body)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Paytm Mitra server unreachable: {exc}")
    if code >= 400:
        raise HTTPException(status_code=code, detail=data.get("detail", "Reservation failed"))
    return data


@router.post("/mitra/drops/{slug}/reservations/{voucher_code}/pay")
def mitra_pay(slug: str, voucher_code: str, payload: MitraPayIn):
    if settings.ENV.lower() == "production":
        raise HTTPException(status_code=403, detail="Mock payment disabled in production.")
    try:
        code, data = pay_mitra_drop(slug, voucher_code, payload.event_id)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Paytm Mitra server unreachable: {exc}")
    if code >= 400:
        raise HTTPException(status_code=code, detail=data.get("detail", "Payment failed"))
    return data


@router.get("/demand-requests", response_model=List[DemandRequestOut])
def list_demand_requests(db: Session = Depends(get_db)):
    rows = db.query(DemandRequest).order_by(DemandRequest.id.desc()).limit(30).all()
    return [
        DemandRequestOut(
            id=r.id,
            query_text=r.query_text,
            locality=r.locality,
            customer_name=r.customer_name,
            synced_to_mitra=r.synced_to_mitra,
            mitra_merchant_id=r.mitra_merchant_id,
            sync_note=r.sync_note,
            created_at=r.created_at.isoformat() if r.created_at else None,
        )
        for r in rows
    ]


@router.post("/demand-requests", response_model=DemandRequestOut, status_code=status.HTTP_201_CREATED)
def submit_demand_request(payload: DemandRequestIn, db: Session = Depends(get_db)):
    """Save an unmet customer product search and sync it into Paytm Mitra X-RAY."""
    ok, note = push_demand_to_mitra(
        payload.query_text,
        payload.locality,
        payload.customer_name,
        merchant_id=payload.mitra_merchant_id,
    )
    row = DemandRequest(
        query_text=payload.query_text.strip(),
        locality=payload.locality.strip(),
        customer_name=payload.customer_name.strip(),
        synced_to_mitra=ok,
        mitra_merchant_id=payload.mitra_merchant_id,
        sync_note=note,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return DemandRequestOut(
        id=row.id,
        query_text=row.query_text,
        locality=row.locality,
        customer_name=row.customer_name,
        synced_to_mitra=row.synced_to_mitra,
        mitra_merchant_id=row.mitra_merchant_id,
        sync_note=row.sync_note,
        created_at=row.created_at.isoformat() if row.created_at else None,
    )

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.config import settings
from app.models.entities import Merchant, verify_password
from app.security import issue_token

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    email: str
    password: str


class MerchantProfile(BaseModel):
    id: int
    name: str
    email: str
    capabilities: List[str]
    capacity_per_day: int
    budget_paise: int


class LoginResponse(BaseModel):
    token: str
    token_type: str = "Bearer"
    expires_in: int
    merchant: MerchantProfile
    message: str


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    merchant = db.query(Merchant).filter(Merchant.email == payload.email.strip().lower()).first()
    if not merchant or not verify_password(payload.password, merchant.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    return LoginResponse(
        token=issue_token(merchant.id),
        expires_in=settings.TOKEN_TTL_SECONDS,
        merchant=MerchantProfile(
            id=merchant.id,
            name=merchant.name,
            email=merchant.email,
            capabilities=merchant.capabilities or [],
            capacity_per_day=merchant.capacity_per_day,
            budget_paise=merchant.budget_paise,
        ),
        message="Login successful",
    )

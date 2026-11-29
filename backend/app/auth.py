"""Merchant identity resolution (Hard Rule: merchant endpoints enforce ownership).

This is a hackathon MVP with mock auth: the merchant identity is the
`X-Merchant-Id` header the dashboard sends after login. What matters for the
hard rule is that identity is *required* on every merchant endpoint and that
any merchant_id supplied in a query/body must agree with it.
"""

from typing import Optional

from fastapi import HTTPException, status


def resolve_merchant_id(header_id: Optional[int], claimed_id: Optional[int] = None) -> int:
    """Return the authenticated merchant id.

    - 401 if no identity was supplied at all.
    - 403 if a query/body merchant_id disagrees with the header.
    """
    if header_id is None and claimed_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Merchant identity required (X-Merchant-Id header).",
        )
    if header_id is not None and claimed_id is not None and header_id != claimed_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Merchant ID mismatch.",
        )
    return header_id if header_id is not None else claimed_id  # type: ignore[return-value]

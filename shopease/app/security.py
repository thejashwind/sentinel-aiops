import os
import secrets

from fastapi import Header, HTTPException


def require_shopease_control_key(
    x_shopease_key: str | None = Header(
        default=None,
        alias="X-ShopEase-Key",
    ),
) -> None:
    """Protect ShopEase failure-control endpoints."""
    expected = os.getenv("SHOPEASE_CONTROL_KEY", "").strip()
    # Fail closed: never allow public control if the key is missing.
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="ShopEase control authentication is not configured.",
        )

    if not x_shopease_key or not secrets.compare_digest(
        x_shopease_key, expected
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing X-ShopEase-Key header.",
        )

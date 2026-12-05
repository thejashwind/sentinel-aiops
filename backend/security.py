"""Access control helpers for SENTINEL production deployments.

When SENTINEL_API_KEY is set, all sensitive/mutating control endpoints
(investigation, execution, human approval, verification, and Chaos Lab)
require a matching X-Sentinel-Key request header.
"""

import os
import secrets

from fastapi import Header, HTTPException


def get_configured_api_key() -> str:
    """Return the configured operator API key, or empty string if disabled."""
    return os.getenv("SENTINEL_API_KEY", "").strip()


def is_auth_enabled() -> bool:
    """Return True when operator authentication is enforced."""
    return bool(get_configured_api_key())


def require_operator_key(
    x_sentinel_key: str | None = Header(default=None, alias="X-Sentinel-Key"),
) -> None:
    """Validate X-Sentinel-Key whenever SENTINEL_API_KEY is configured."""
    expected = get_configured_api_key()
    if not expected:
        return

    if not x_sentinel_key or not secrets.compare_digest(x_sentinel_key, expected):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing X-Sentinel-Key header.",
        )

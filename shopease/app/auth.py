"""Storefront session cookie and password hashing helpers for ShopEase.

Completely separate from SENTINEL's X-ShopEase-Key failure-control auth.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from fastapi import Request, Response

SESSION_COOKIE = "shopease_session"
VISITOR_COOKIE = "shopease_visitor"
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60

_RUNTIME_SESSION_SECRET = os.getenv("SHOPEASE_SESSION_SECRET", "").strip() or secrets.token_hex(32)


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and a random 16-byte salt."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${digest.hex()}"


def verify_password(password: str, stored_value: str) -> bool:
    """Verify a password against a PBKDF2 hash or legacy demo value."""
    if not stored_value:
        return False
    if stored_value.startswith("pbkdf2_sha256$"):
        parts = stored_value.split("$", 2)
        if len(parts) != 3:
            return False
        _, salt, expected_hex = parts
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000
        )
        return hmac.compare_digest(digest.hex(), expected_hex)
    return hmac.compare_digest(password, stored_value)


def create_session_token(user_id: int) -> str:
    """Create an HMAC-signed session token for an authenticated user."""
    payload = {"uid": int(user_id), "exp": int(time.time()) + SESSION_TTL_SECONDS}
    encoded = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    sig = hmac.new(
        _RUNTIME_SESSION_SECRET.encode("utf-8"),
        encoded.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{encoded}.{sig}"


def verify_session_token(token: str | None) -> int | None:
    """Return user_id if the signed session token is valid and unexpired."""
    if not token or "." not in token:
        return None
    encoded, sig = token.rsplit(".", 1)
    expected_sig = hmac.new(
        _RUNTIME_SESSION_SECRET.encode("utf-8"),
        encoded.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(encoded.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return int(payload["uid"])
    except (ValueError, KeyError, TypeError):
        return None


def get_request_identity(request: Request) -> tuple[int | None, str]:
    """Return (user_id_or_None, owner_key) for the incoming HTTP request."""
    user_id = verify_session_token(request.cookies.get(SESSION_COOKIE))
    if user_id is not None:
        return user_id, f"user:{user_id}"

    visitor_id = (request.cookies.get(VISITOR_COOKIE) or "").strip()
    if visitor_id and len(visitor_id) <= 64 and visitor_id.replace("-", "").isalnum():
        return None, f"guest:{visitor_id}"

    new_visitor = secrets.token_hex(16)
    return None, f"guest:{new_visitor}"


def attach_visitor_cookie(response: Response, owner_key: str) -> None:
    """Persist guest visitor ID cookie across page refreshes when needed."""
    if owner_key.startswith("guest:"):
        visitor_id = owner_key.split(":", 1)[1]
        response.set_cookie(
            key=VISITOR_COOKIE,
            value=visitor_id,
            max_age=30 * 24 * 60 * 60,
            httponly=True,
            samesite="lax",
        )


def set_session_cookie(response: Response, user_id: int) -> None:
    """Attach an HttpOnly signed session cookie after login/registration."""
    response.set_cookie(
        key=SESSION_COOKIE,
        value=create_session_token(user_id),
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
    )


def clear_session_cookie(response: Response) -> None:
    """Remove session cookie on logout."""
    response.delete_cookie(key=SESSION_COOKIE, samesite="lax")

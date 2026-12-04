"""JWT session authentication and RBAC for Bolo (worker, manager, admin)."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import Header, HTTPException, Request

_JWT_SECRET = os.getenv("BOLO_JWT_SECRET", "bolo-dev-jwt-secret-change-in-prod")
_JWT_ALG = "HS256"


def issue_session_token(
    *,
    subject: str,
    tenant_id: str,
    role: str,
    ttl_hours: int = 12,
) -> str:
    """Issue a signed JWT carrying tenant_id and role."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "tenant_id": tenant_id,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=ttl_hours)).timestamp()),
    }
    return jwt.encode(payload, _JWT_SECRET, algorithm=_JWT_ALG)


def decode_session_token(token: str) -> dict[str, Any]:
    """Verify and decode a signed Bolo JWT."""
    try:
        return jwt.decode(token, _JWT_SECRET, algorithms=[_JWT_ALG])
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail=f"Invalid auth token: {exc}") from exc


def get_optional_claims(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any] | None:
    """Decode Bearer JWT if present; enforce if BOLO_AUTH_REQUIRED=1."""
    identity = getattr(request.state, "identity", None)
    if identity:
        return {"sub": identity["uid"], "tenant_id": identity["tenant_id"], "role": "admin" if identity["access_role"] in {"admin", "owner"} else identity["access_role"]}
    required = os.getenv("BOLO_AUTH_REQUIRED", "0") == "1"
    if not authorization:
        if required:
            raise HTTPException(status_code=401, detail="Missing Authorization header")
        return None
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Expected Bearer token")
    token = authorization.split(" ", 1)[1].strip()
    return decode_session_token(token)


def require_role(claims: dict[str, Any] | None, allowed_roles: set[str]) -> None:
    """Enforce RBAC when auth is active."""
    if claims is None:
        return
    if claims.get("role") not in allowed_roles:
        raise HTTPException(status_code=403, detail=f"Role '{claims.get('role')}' not permitted")


def manager_pin_required() -> bool:
    """Deployed demos set BOLO_MANAGER_PIN so only the manager can approve claims."""
    return bool(os.getenv("BOLO_MANAGER_PIN"))


def check_manager_pin(pin: str | None) -> None:
    import hmac

    expected = os.getenv("BOLO_MANAGER_PIN", "")
    if not expected:
        return
    if not pin or not hmac.compare_digest(str(pin), expected):
        raise HTTPException(status_code=403, detail="Wrong manager PIN")

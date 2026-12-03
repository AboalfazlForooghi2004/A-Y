"""Optional Bearer-token authentication dependency for internal service APIs."""
from __future__ import annotations

import hmac
from fastapi import Header, HTTPException


def make_bearer_verifier(expected_token: str):
    token = (expected_token or "").strip()

    async def verify_token(authorization: str | None = Header(default=None)) -> None:
        if not token:
            return
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Missing Bearer token")
        provided = authorization[7:].strip()
        if not hmac.compare_digest(provided, token):
            raise HTTPException(status_code=403, detail="Invalid service token")

    return verify_token

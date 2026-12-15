"""Signed QR tokens (spec §8.2): HMAC-SHA256 over a compact JSON payload, exp = now + ttl (60 s)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from fastapi import Header, HTTPException

from .config import get_settings


class QRError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code  # bad_format | bad_signature | expired


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def issue_token(subject_type: str, subject_id: str, ttl_seconds: int, secret: str, now: float | None = None) -> dict[str, Any]:
    now = time.time() if now is None else now
    exp = int(now) + int(ttl_seconds)
    payload = {"t": subject_type, "id": subject_id, "exp": exp, "n": secrets.token_hex(4)}
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    return {"token": f"{body}.{sig}", "exp": exp, "ttl_seconds": int(ttl_seconds)}


def verify_token(token: str, secret: str, now: float | None = None) -> dict[str, Any]:
    now = time.time() if now is None else now
    try:
        body, sig = token.strip().split(".")
        expected = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    except Exception as e:  # noqa: BLE001
        raise QRError("bad_format") from e
    if not hmac.compare_digest(sig, expected):
        raise QRError("bad_signature")
    try:
        payload = json.loads(_unb64(body))
    except Exception as e:  # noqa: BLE001
        raise QRError("bad_format") from e
    if now > payload["exp"]:
        raise QRError("expired")
    return payload


def require_service_key(x_reloop_key: str | None = Header(default=None)) -> None:
    """Optional guard for n8n-facing endpoints (enabled with REQUIRE_SERVICE_KEY=1)."""
    s = get_settings()
    if s.require_service_key and (not s.n8n_shared_secret or x_reloop_key != s.n8n_shared_secret):
        raise HTTPException(status_code=401, detail="missing or bad X-ReLoop-Key")

"""Outbound Rafiq calls after a delivery (Part D): n8n first, direct Pipecat fallback. Never raises.

1. post the n8n event (e.g. "delivery_verified"); n8n's workflow then asks Pipecat to call the worker;
2. if n8n did not answer 2xx (N8N_BASE_URL empty, error, non-2xx), the backend POSTs
   {worker_id, reason, mission_id} to PIPECAT_CALLS_URL itself (header X-ReLoop-Key, ~2 s timeout).
Every attempt is kept in OUTBOUND (GET /admin/outbound-calls).
"""
from __future__ import annotations

import logging
from collections import deque
from typing import Any

import httpx

from ..config import get_settings
from ..models import utcnow
from . import n8n_client

log = logging.getLogger("reloop.calls")
OUTBOUND: deque = deque(maxlen=100)
CALL_TIMEOUT_S = 2.0


def _http_post(url: str, json: dict[str, Any], headers: dict[str, str], timeout: float) -> int:
    """Single network seam (monkeypatched in tests). Returns the HTTP status code."""
    return httpx.post(url, json=json, headers=headers, timeout=timeout).status_code


def direct_call(worker_id: str | None, mission_id: str | None, reason: str) -> dict[str, Any]:
    s = get_settings()
    body = {"worker_id": worker_id, "reason": reason, "mission_id": mission_id}
    if not s.pipecat_calls_url:
        return {"via": "pipecat_direct", "status": "noop (PIPECAT_CALLS_URL empty)", "request": body}
    try:
        code = _http_post(s.pipecat_calls_url, body, {"X-ReLoop-Key": s.n8n_shared_secret}, CALL_TIMEOUT_S)
        status = f"http {code}"
    except Exception as e:  # noqa: BLE001 - a missing voice bot must never break a delivery
        status = f"error {type(e).__name__}"
        log.warning(f"direct Pipecat call failed (degraded): {status}")
    return {"via": "pipecat_direct", "status": status, "request": body}


def queue_call(event: str, payload: dict[str, Any], worker_id: str | None, mission_id: str | None,
               reason: str) -> dict[str, Any]:
    """n8n event, else direct Pipecat call. Returns (and records) the attempt."""
    rec = n8n_client.post_event_sync(event, payload)
    attempt: dict[str, Any] = {"at": utcnow().isoformat(), "event": event, "worker_id": worker_id,
                               "mission_id": mission_id, "reason": reason, "n8n_status": rec["status"]}
    if n8n_client.succeeded(rec):
        attempt.update({"via": "n8n", "status": rec["status"]})
    else:
        attempt.update(direct_call(worker_id, mission_id, reason))
    attempt["ok"] = str(attempt["status"]).startswith("http 2")
    OUTBOUND.appendleft(attempt)
    return attempt


def delivery_confirmation(mission_id: str, worker_id: str | None, worker_share: float | None,
                          status: str) -> dict[str, Any]:
    """After verification: n8n 'delivery_verified' {mission_id, worker_id, worker_share, status}, else direct call."""
    return queue_call("delivery_verified", {"mission_id": mission_id, "worker_id": worker_id,
                                            "worker_share": worker_share, "status": status},
                      worker_id, mission_id, "delivery_confirmed")


def payment_check_call(mission_id: str, worker_id: str | None, amount: float | None) -> dict[str, Any]:
    """Collaborator platform (decision #67): after 'I paid the worker in cash', Rafiq calls the worker and asks
    'did you receive X dinars in cash?'. n8n 'payment_check' {mission_id, worker_id, amount}, else direct Pipecat call
    with reason=payment_check."""
    return queue_call("payment_check", {"mission_id": mission_id, "worker_id": worker_id, "amount": amount},
                      worker_id, mission_id, "payment_check")

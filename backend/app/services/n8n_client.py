"""Backend -> n8n events (spec §10.4). No-op when N8N_BASE_URL is empty; never raises."""
from __future__ import annotations

import logging
from collections import deque
from typing import Any

import httpx

from ..config import get_settings

log = logging.getLogger("reloop.n8n")
SENT: deque = deque(maxlen=200)  # what we tried to send (visible in GET /admin/n8n-events)

EVENTS = {"bag_created", "mission_completed", "contest_opened", "heat_overridden", "unwell_reported", "fraud_flagged"}


async def post_event(name: str, payload: dict[str, Any]) -> dict[str, Any]:
    s = get_settings()
    record = {"event": name, "payload": payload, "status": "skipped"}
    if not s.n8n_base_url:
        record["status"] = "noop (N8N_BASE_URL empty)"
        SENT.appendleft(record)
        return record
    url = f"{s.n8n_base_url.rstrip('/')}/webhook/events/{name}"
    try:
        async with httpx.AsyncClient(timeout=s.n8n_tool_timeout_s) as client:
            r = await client.post(url, json={"event": name, **payload},
                                  headers={"X-ReLoop-Key": s.n8n_shared_secret})
        record["status"] = f"http {r.status_code}"
    except Exception as e:  # noqa: BLE001 - n8n down must never break the demo
        record["status"] = f"error {type(e).__name__}"
        log.warning("n8n event failed (degraded, continuing)", extra={"event": record})
    SENT.appendleft(record)
    return record

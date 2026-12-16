"""SMS stub (spec §3.2): logs + in-memory outbox in demo. Real provider later."""
from __future__ import annotations

import logging
from collections import deque
from datetime import datetime, timezone

from ..logging_setup import redact_phone

log = logging.getLogger("reloop.sms")
OUTBOX: deque = deque(maxlen=200)


def send_sms(to_phone: str | None, text: str, kind: str = "info") -> dict:
    msg = {"to": redact_phone(to_phone or ""), "text": text, "kind": kind,
           "at": datetime.now(timezone.utc).isoformat(), "provider": "console"}
    OUTBOX.appendleft(msg)
    log.info("SMS (simulated)", extra={"sms": msg})
    return msg

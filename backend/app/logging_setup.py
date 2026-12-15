"""Structured JSON logs with phone-number redaction (spec §15)."""
from __future__ import annotations

import json
import logging
import re

PHONE_RE = re.compile(r"\+?\d[\d \-]{6,}\d")


def redact_phone(text: str) -> str:
    def _r(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        return "***" + digits[-2:] if len(digits) >= 2 else "***"
    return PHONE_RE.sub(_r, text or "")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        base = {"level": record.levelname, "logger": record.name, "msg": redact_phone(record.getMessage())}
        for key in ("sms", "event", "tool", "extra_data"):
            if hasattr(record, key):
                base[key] = json.loads(redact_phone(json.dumps(getattr(record, key), default=str)))
        if record.exc_info:
            base["exc"] = self.formatException(record.exc_info)
        return json.dumps(base, ensure_ascii=False)


def setup_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    if any(isinstance(h.formatter, JsonFormatter) for h in root.handlers):
        return
    h = logging.StreamHandler()
    h.setFormatter(JsonFormatter())
    root.handlers = [h]
    root.setLevel(level)

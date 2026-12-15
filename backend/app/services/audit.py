"""Audit log (spec §9.7): every quote, override, contest decision, payment, fund entry, heat override."""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from ..models import AuditLog


def _clean(v: Any) -> Any:
    return json.loads(json.dumps(v, default=str))


def log(db: Session, actor: str, action: str, entity: str, entity_id: str | None, payload: Any = None) -> None:
    db.add(AuditLog(actor=actor, action=action, entity=entity, entity_id=entity_id, payload=_clean(payload or {})))

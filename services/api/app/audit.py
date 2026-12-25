"""Append-only audit trail helper."""
from __future__ import annotations

from .models import AuditLog


def audit(db, actor_type: str, actor_id: str | None, action: str, entity_type: str | None = None,
          entity_id: str | None = None, detail: dict | None = None) -> None:
    db.add(
        AuditLog(
            actor_type=actor_type,
            actor_id=str(actor_id) if actor_id is not None else None,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            detail=detail or {},
        )
    )

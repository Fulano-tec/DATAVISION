from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.models import AuditEvent


def record_event(db: Session, user_id: uuid.UUID | None, action: str, entity_type: str | None = None,
                 entity_id=None, ip: str | None = None, details: dict | None = None) -> None:
    """Registra evento de auditoria (adiciona à sessão; o commit fica com o chamador)."""
    db.add(AuditEvent(user_id=user_id, action=action, entity_type=entity_type,
                      entity_id=str(entity_id) if entity_id else None, ip=ip, details=details or {}))

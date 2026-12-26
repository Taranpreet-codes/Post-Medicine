import json
from typing import Any
from sqlalchemy.orm import Session

from app.models import AuditLog, User


def log_audit(
    db: Session,
    actor: User | None,
    action: str,
    entity_type: str,
    entity_id: int | None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Record an immutable audit log entry."""
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_role=actor.role if actor else "system",
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details_json=json.dumps(details, ensure_ascii=False, default=str) if details else None,
    )
    db.add(entry)
    return entry

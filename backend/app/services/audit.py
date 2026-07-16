from typing import Any

from sqlalchemy.orm import Session

from ..models import AuditEvent


def record_audit(
    db: Session, action: str, case_id: str | None = None, details: dict[str, Any] | None = None
) -> AuditEvent:
    event = AuditEvent(case_id=case_id, action=action, details=details or {})
    db.add(event)
    return event

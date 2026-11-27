"""Audit event logging service."""

from __future__ import annotations

import uuid
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.app.models.audit_event import AuditEvent


def record_audit_event(
    db: Session,
    session_id: Optional[str],
    event_type: str,
    from_state: Optional[str] = None,
    to_state: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
    actor_user_id: Optional[str] = None,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
) -> AuditEvent:
    """Persist an immutable audit event without storing raw biometric media or secrets."""
    event = AuditEvent(
        id=f"aud_{uuid.uuid4().hex[:12]}",
        session_id=session_id,
        actor_user_id=actor_user_id,
        resource_type=resource_type,
        resource_id=resource_id,
        event_type=event_type,
        from_state=from_state,
        to_state=to_state,
        details=details,
    )
    db.add(event)
    return event

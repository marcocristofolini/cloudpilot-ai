from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog
from app.observability import correlation_id
from app.safety import redact_obj


def audit(
    db: Session,
    *,
    actor: str,
    action: str,
    resource: str,
    outcome: str,
    team_id: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    """Append an audit record. Details are secret-redacted before they are stored."""
    db.add(
        AuditLog(
            actor=actor,
            team_id=team_id,
            action=action,
            resource=resource,
            outcome=outcome,
            correlation_id=correlation_id.get(),
            detail=redact_obj(detail or {}),
        )
    )
    db.commit()

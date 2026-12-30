from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog, User


def audit(db: Session, user: User | None, action: str, entity_type: str,
          entity_id: int | str | None = None, request: Request | None = None, **detail):
    db.add(AuditLog(
        user_id=user.id if user else None, action=action, entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None, detail=detail,
        ip=request.client.host if request and request.client else None,
    ))

import json

from app.extensions import db
from app.models import AuditLog


def record(actor_id, action, target_type, target_id, meta=None):
    """Write one audit row. meta is a dict or None; stored as JSON text."""
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        meta=json.dumps(meta) if meta is not None else None,
    )
    db.session.add(entry)
    return entry



def list_recent(limit=200):
    """Return the most recent audit entries, newest first."""
    if limit < 1:
        limit = 200
    return (
        AuditLog.query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
        .all()
    )

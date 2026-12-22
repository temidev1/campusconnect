from datetime import datetime, timezone

from app.extensions import db

ACTIONS = (
    "opportunity_created",
    "opportunity_approved",
    "opportunity_rejected",
    "opportunity_expired",
    "opportunity_edited",
    "user_created",
    "user_deactivated",
    "user_password_changed",
)

TARGET_TYPES = (
    "opportunity",
    "user",
)


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AuditLog(db.Model):
    __tablename__ = "audit_log"

    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    action = db.Column(db.String(40), nullable=False)
    target_type = db.Column(db.String(30), nullable=False)
    target_id = db.Column(db.Integer, nullable=False)
    # Python attribute name is 'meta' because SQLAlchemy reserves 'metadata'.
    # The database column name stays 'metadata' as approved in DATABASE_DESIGN.md.
    meta = db.Column("metadata", db.Text, nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=False),
        default=utcnow,
        nullable=False,
        index=True,
    )

    def __repr__(self) -> str:
        return f"<AuditLog {self.action} {self.target_type}#{self.target_id}>"

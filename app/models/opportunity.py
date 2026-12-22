from datetime import datetime, timezone

from app.extensions import db

CATEGORIES = (
    "scholarship",
    "internship",
    "course",
    "fellowship",
    "competition",
    "conference",
)

STATUSES = (
    "pending",
    "approved",
    "rejected",
    "expired",
    "archived",
)


def utcnow():
    """Naive UTC timestamp matching DateTime(timezone=False) storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Opportunity(db.Model):
    __tablename__ = "opportunities"

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(200), unique=True, nullable=False)
    title = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(40), nullable=False, index=True)
    summary = db.Column(db.Text, nullable=False)
    description = db.Column(db.Text, nullable=False)
    organization = db.Column(db.String(160), nullable=False)

    source_url = db.Column(db.Text, nullable=False)
    source_checked_at = db.Column(db.DateTime(timezone=False), nullable=True)

    deadline = db.Column(db.Date, nullable=True, index=True)
    start_date = db.Column(db.Date, nullable=True)
    location = db.Column(db.String(120), nullable=True)
    is_remote = db.Column(db.Boolean, default=False, nullable=False)
    eligibility = db.Column(db.Text, nullable=True)
    how_to_apply = db.Column(db.Text, nullable=True)

    status = db.Column(db.String(20), default="pending", nullable=False, index=True)
    rejection_reason = db.Column(db.Text, nullable=True)

    submitted_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    reviewed_at = db.Column(db.DateTime(timezone=False), nullable=True)

    created_at = db.Column(
        db.DateTime(timezone=False),
        default=utcnow,
        nullable=False,
    )
    updated_at = db.Column(
        db.DateTime(timezone=False),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )

    __table_args__ = (
        db.Index(
            "ix_opportunities_status_deadline",
            "status",
            "deadline",
        ),
    )

    def __repr__(self) -> str:
        return f"<Opportunity {self.slug} [{self.status}]>"

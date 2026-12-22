from datetime import datetime, timezone

from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Bookmark(db.Model):
    __tablename__ = "bookmarks"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    opportunity_id = db.Column(
        db.Integer,
        db.ForeignKey("opportunities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at = db.Column(
        db.DateTime(timezone=False),
        default=utcnow,
        nullable=False,
    )

    __table_args__ = (
        db.UniqueConstraint("user_id", "opportunity_id", name="uq_bookmark_user_opportunity"),
    )

    def __repr__(self) -> str:
        return f"<Bookmark user={self.user_id} opportunity={self.opportunity_id}>"

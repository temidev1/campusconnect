from sqlalchemy import func

from app.extensions import db
from app.models import Opportunity, User


def dashboard_counts():
    """Return counts for each opportunity status plus total users."""
    rows = (
        db.session.query(Opportunity.status, func.count(Opportunity.id))
        .group_by(Opportunity.status)
        .all()
    )
    counts = {
        "pending": 0,
        "approved": 0,
        "rejected": 0,
        "expired": 0,
        "archived": 0,
    }
    for status, count in rows:
        if status in counts:
            counts[status] = count
    counts["users"] = db.session.query(func.count(User.id)).scalar() or 0
    return counts


def list_users(page=1, per_page=50):
    """Paginated list of users ordered by created_at DESC."""
    if page < 1:
        page = 1
    if per_page < 1:
        per_page = 50

    total = db.session.query(func.count(User.id)).scalar() or 0
    users = (
        User.query.order_by(User.created_at.desc(), User.id.desc())
        .limit(per_page)
        .offset((page - 1) * per_page)
        .all()
    )
    pages = (total + per_page - 1) // per_page if total else 0
    return {
        "users": users,
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": pages,
    }

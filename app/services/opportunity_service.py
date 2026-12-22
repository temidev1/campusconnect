from datetime import datetime, timezone

from app.extensions import db
from app.models import Opportunity
from app.models.opportunity import CATEGORIES
from app.services import audit_service


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _validate_source_url(url):
    if not url or not (url.startswith("http://") or url.startswith("https://")):
        return "source_url must start with http:// or https://"
    return None


def create(data, actor):
    """Create a new Opportunity in pending status."""
    error = _validate_source_url(data.get("source_url"))
    if error:
        return {"ok": False, "error": error}

    if data.get("category") not in CATEGORIES:
        return {"ok": False, "error": f"Invalid category: {data.get('category')!r}"}

    required = ("slug", "title", "summary", "description", "organization", "source_url")
    for field in required:
        if not data.get(field):
            return {"ok": False, "error": f"Missing required field: {field}"}

    opp = Opportunity(
        slug=data["slug"],
        title=data["title"],
        category=data["category"],
        summary=data["summary"],
        description=data["description"],
        organization=data["organization"],
        source_url=data["source_url"],
        source_checked_at=None,
        deadline=data.get("deadline"),
        start_date=data.get("start_date"),
        location=data.get("location"),
        is_remote=bool(data.get("is_remote", False)),
        eligibility=data.get("eligibility"),
        how_to_apply=data.get("how_to_apply"),
        status="pending",
        submitted_by=actor.id,
    )
    db.session.add(opp)
    db.session.flush()

    audit_service.record(
        actor_id=actor.id,
        action="opportunity_created",
        target_type="opportunity",
        target_id=opp.id,
        meta=None,
    )
    db.session.commit()
    return {"ok": True, "opportunity": opp}


def approve(opp_id, actor):
    """Approve a pending Opportunity."""
    opp = db.session.get(Opportunity, opp_id)
    if opp is None:
        return {"ok": False, "error": "Opportunity not found"}

    if opp.status != "pending":
        return {"ok": False, "error": f"Cannot approve from status {opp.status!r}"}

    error = _validate_source_url(opp.source_url)
    if error:
        return {"ok": False, "error": error}

    now = _utcnow()
    opp.status = "approved"
    opp.reviewed_by = actor.id
    opp.reviewed_at = now
    opp.source_checked_at = now

    meta = {"self_approval": True} if actor.id == opp.submitted_by else None
    audit_service.record(
        actor_id=actor.id,
        action="opportunity_approved",
        target_type="opportunity",
        target_id=opp.id,
        meta=meta,
    )
    db.session.commit()
    return {"ok": True, "opportunity": opp}


def reject(opp_id, reason, actor):
    """Reject a pending Opportunity with a required reason."""
    opp = db.session.get(Opportunity, opp_id)
    if opp is None:
        return {"ok": False, "error": "Opportunity not found"}

    if opp.status != "pending":
        return {"ok": False, "error": f"Cannot reject from status {opp.status!r}"}

    if not reason or not reason.strip():
        return {"ok": False, "error": "Rejection reason is required"}

    now = _utcnow()
    opp.status = "rejected"
    opp.rejection_reason = reason.strip()
    opp.reviewed_by = actor.id
    opp.reviewed_at = now

    audit_service.record(
        actor_id=actor.id,
        action="opportunity_rejected",
        target_type="opportunity",
        target_id=opp.id,
        meta={"reason": reason.strip()},
    )
    db.session.commit()
    return {"ok": True, "opportunity": opp}


def list_approved(category=None, deadline_before=None, remote_only=False, limit=None):
    """Return approved opportunities ordered by deadline then recency."""
    query = Opportunity.query.filter_by(status="approved")

    if category:
        query = query.filter_by(category=category)
    if remote_only:
        query = query.filter_by(is_remote=True)
    if deadline_before:
        query = query.filter(Opportunity.deadline <= deadline_before)

    query = query.order_by(
        Opportunity.deadline.asc().nullslast(),
        Opportunity.created_at.desc(),
    )
    if limit:
        query = query.limit(limit)
    return query.all()

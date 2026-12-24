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



PUBLICLY_EDITABLE_FIELDS = (
    "slug",
    "title",
    "category",
    "summary",
    "description",
    "organization",
    "source_url",
    "deadline",
    "start_date",
    "location",
    "is_remote",
    "eligibility",
    "how_to_apply",
)

_REQUIRED_NON_EMPTY = ("title", "summary", "description", "organization", "source_url")


def _coerce_date(value):
    if value is None:
        return None
    if isinstance(value, str):
        v = value.strip()
        if not v:
            return None
        from datetime import date as _date
        return _date.fromisoformat(v)
    return value


def _derive_slug(title, existing_slug_to_ignore=None):
    base = (title or "").strip().lower()
    base = "".join(c if c.isalnum() else "-" for c in base)
    base = "-".join(part for part in base.split("-") if part)
    base = base or "opportunity"
    candidate = base[:200]
    suffix = 2
    while True:
        query = Opportunity.query.filter_by(slug=candidate)
        if existing_slug_to_ignore is not None:
            query = query.filter(Opportunity.id != existing_slug_to_ignore)
        if query.first() is None:
            return candidate
        tail = f"-{suffix}"
        candidate = (base[: 200 - len(tail)]) + tail
        suffix += 1


def _is_empty(value):
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def update(opp_id, data, actor):
    """Update publicly editable fields on an opportunity.

    - Whitelisted fields only; anything else in data is ignored.
    - Approved items reopen to pending when any public field changes,
      clearing verification metadata.
    - Rejected items reopen to pending, rejection_reason cleared.
    - Pending items stay pending.
    - Expired/archived items cannot be edited.
    - An unchanged submission does not reopen and writes no audit row.
    """
    opp = db.session.get(Opportunity, opp_id)
    if opp is None:
        return {"ok": False, "error": "Opportunity not found"}

    if opp.status in ("expired", "archived"):
        return {"ok": False, "error": "Cannot edit expired or archived opportunities"}

    incoming = {k: v for k, v in data.items() if k in PUBLICLY_EDITABLE_FIELDS}

    if "category" in incoming:
        if incoming["category"] not in CATEGORIES:
            return {"ok": False, "error": f"Invalid category: {incoming['category']!r}"}

    if "source_url" in incoming:
        err = _validate_source_url(incoming["source_url"])
        if err:
            return {"ok": False, "error": err}

    for field in _REQUIRED_NON_EMPTY:
        if field in incoming and _is_empty(incoming[field]):
            return {"ok": False, "error": f"Missing required field: {field}"}

    if "deadline" in incoming:
        try:
            incoming["deadline"] = _coerce_date(incoming["deadline"])
        except ValueError:
            return {"ok": False, "error": "Invalid deadline format (use YYYY-MM-DD)"}

    if "start_date" in incoming:
        try:
            incoming["start_date"] = _coerce_date(incoming["start_date"])
        except ValueError:
            return {"ok": False, "error": "Invalid start_date format (use YYYY-MM-DD)"}

    if "is_remote" in incoming:
        incoming["is_remote"] = bool(incoming["is_remote"])

    title_for_slug = incoming.get("title", opp.title)
    if "slug" in incoming:
        candidate = (incoming["slug"] or "").strip()
        if candidate:
            clash = (
                Opportunity.query.filter_by(slug=candidate)
                .filter(Opportunity.id != opp.id)
                .first()
            )
            if clash is not None:
                return {"ok": False, "error": f"Slug already in use: {candidate}"}
            incoming["slug"] = candidate
        else:
            incoming["slug"] = _derive_slug(title_for_slug, existing_slug_to_ignore=opp.id)

    changed_fields = []
    for field, value in incoming.items():
        current = getattr(opp, field)
        if current != value:
            setattr(opp, field, value)
            changed_fields.append(field)

    changed_fields.sort()

    reopened = False
    if changed_fields:
        if opp.status == "pending":
            reopened = False
        elif opp.status == "rejected":
            opp.status = "pending"
            opp.rejection_reason = None
            reopened = True
        elif opp.status == "approved":
            opp.status = "pending"
            opp.source_checked_at = None
            opp.reviewed_by = None
            opp.reviewed_at = None
            reopened = True

    if changed_fields or reopened:
        audit_service.record(
            actor_id=actor.id,
            action="opportunity_edited",
            target_type="opportunity",
            target_id=opp.id,
            meta={"changed": changed_fields, "reopened": reopened},
        )
        db.session.commit()

    return {
        "ok": True,
        "opportunity": opp,
        "changed": changed_fields,
        "reopened": reopened,
    }

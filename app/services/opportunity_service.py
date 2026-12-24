from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError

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

    required = ("title", "summary", "description", "organization", "source_url")
    for field in required:
        if not data.get(field):
            return {"ok": False, "error": f"Missing required field: {field}"}

    raw_slug = data.get("slug")
    if raw_slug and str(raw_slug).strip():
        slug, slug_err = _normalise_slug(raw_slug, owner_id=None, from_title=False)
    else:
        slug, slug_err = _normalise_slug(data["title"], owner_id=None, from_title=True)
    if slug_err:
        return {"ok": False, "error": slug_err}

    try:
        is_remote = _coerce_bool(data.get("is_remote", False))
    except ValueError:
        return {"ok": False, "error": "Invalid is_remote value"}

    opp = Opportunity(
        slug=slug,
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
        is_remote=is_remote,
        eligibility=data.get("eligibility"),
        how_to_apply=data.get("how_to_apply"),
        status="pending",
        submitted_by=actor.id,
    )
    try:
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
    except IntegrityError as exc:
        db.session.rollback()
        msg = str(exc).lower()
        if "slug" in msg and "unique" in msg:
            return {"ok": False, "error": f"Slug already in use: {slug}"}
        raise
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


SLUG_MAX_LEN = 200

_TRUE_STRINGS = {"true", "1", "yes", "on"}
_FALSE_STRINGS = {"false", "0", "no", "off", ""}


def _coerce_bool(value):
    """Safely interpret a boolean-ish value. Raises ValueError on unknown input."""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)):
        if value == 0:
            return False
        if value == 1:
            return True
        raise ValueError("Invalid boolean value")
    if isinstance(value, str):
        v = value.strip().lower()
        if v in _TRUE_STRINGS:
            return True
        if v in _FALSE_STRINGS:
            return False
        raise ValueError("Invalid boolean value")
    raise ValueError("Invalid boolean value")


def _slugify(raw):
    base = (raw or "").strip().lower()
    base = "".join(c if c.isalnum() else "-" for c in base)
    base = "-".join(part for part in base.split("-") if part)
    return base


def _normalise_slug(value, owner_id=None, *, from_title=False):
    """Return (slug, error).

    - Generated slugs (from_title=True) auto-suffix -2, -3 ... on collision.
    - Supplied slugs (from_title=False) reject on collision with another row.
    - Supplied slugs over SLUG_MAX_LEN are rejected.
    - Generated slugs are truncated to SLUG_MAX_LEN.
    - owner_id excludes the row being edited from the uniqueness check.
    """
    slug = _slugify(value)
    if not slug:
        return None, "slug must not be empty"
    if len(slug) > SLUG_MAX_LEN:
        if not from_title:
            return None, f"slug must be {SLUG_MAX_LEN} characters or fewer"
        slug = slug[:SLUG_MAX_LEN]

    if not from_title:
        query = Opportunity.query.filter_by(slug=slug)
        if owner_id is not None:
            query = query.filter(Opportunity.id != owner_id)
        if query.first() is not None:
            return None, f"Slug already in use: {slug}"
        return slug, None

    candidate = slug
    suffix = 2
    while True:
        query = Opportunity.query.filter_by(slug=candidate)
        if owner_id is not None:
            query = query.filter(Opportunity.id != owner_id)
        if query.first() is None:
            return candidate, None
        tail = f"-{suffix}"
        candidate = (slug[: SLUG_MAX_LEN - len(tail)]) + tail
        suffix += 1
        if suffix > 1000:
            return None, "could not derive a unique slug"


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
        try:
            incoming["is_remote"] = _coerce_bool(incoming["is_remote"])
        except ValueError:
            return {"ok": False, "error": "Invalid is_remote value"}

    title_for_slug = incoming.get("title", opp.title)
    if "slug" in incoming:
        raw_slug = incoming["slug"]
        if raw_slug and str(raw_slug).strip():
            slug, slug_err = _normalise_slug(raw_slug, owner_id=opp.id, from_title=False)
        else:
            slug, slug_err = _normalise_slug(title_for_slug, owner_id=opp.id, from_title=True)
        if slug_err:
            return {"ok": False, "error": slug_err}
        incoming["slug"] = slug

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
        try:
            audit_service.record(
                actor_id=actor.id,
                action="opportunity_edited",
                target_type="opportunity",
                target_id=opp.id,
                meta={"changed": changed_fields, "reopened": reopened},
            )
            db.session.commit()
        except IntegrityError as exc:
            db.session.rollback()
            msg = str(exc).lower()
            if "slug" in msg and "unique" in msg:
                return {"ok": False, "error": f"Slug already in use: {incoming.get('slug', opp.slug)}"}
            raise

    return {
        "ok": True,
        "opportunity": opp,
        "changed": changed_fields,
        "reopened": reopened,
    }



def mark_expired(opp_id, actor):
    """Mark an approved opportunity as expired and write an audit entry."""
    opp = db.session.get(Opportunity, opp_id)
    if opp is None:
        return {"ok": False, "error": "Opportunity not found"}

    if opp.status != "approved":
        return {
            "ok": False,
            "error": f"Cannot expire from status {opp.status!r}",
        }

    opp.status = "expired"
    audit_service.record(
        actor_id=actor.id,
        action="opportunity_expired",
        target_type="opportunity",
        target_id=opp.id,
        meta=None,
    )
    db.session.commit()
    return {"ok": True, "opportunity": opp}

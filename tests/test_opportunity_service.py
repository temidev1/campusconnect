from datetime import date

from app.models import Opportunity, AuditLog
from app.services import opportunity_service


def _make_data(**overrides):
    data = {
        "slug": "test-scholarship-2026",
        "title": "Test Scholarship 2026",
        "category": "scholarship",
        "summary": "A valid test opportunity.",
        "description": "Full description for testing.",
        "organization": "Test Org",
        "source_url": "https://example.com/source",
        "deadline": date(2026, 12, 31),
        "is_remote": True,
    }
    data.update(overrides)
    return data


def test_create_opportunity_starts_pending(db_session, sample_admin):
    result = opportunity_service.create(_make_data(), sample_admin)
    assert result["ok"] is True
    opp = result["opportunity"]
    assert opp.status == "pending"
    assert opp.reviewed_by is None
    assert opp.source_checked_at is None
    assert opp.submitted_by == sample_admin.id
    audit = AuditLog.query.filter_by(action="opportunity_created").all()
    assert len(audit) == 1


def test_create_rejects_bad_source_url(db_session, sample_admin):
    result = opportunity_service.create(
        _make_data(source_url="not-a-url"), sample_admin
    )
    assert result["ok"] is False
    assert "source_url" in result["error"]


def test_approve_sets_verification_fields(db_session, sample_admin):
    created = opportunity_service.create(_make_data(), sample_admin)
    opp = created["opportunity"]
    result = opportunity_service.approve(opp.id, sample_admin)
    assert result["ok"] is True
    opp = result["opportunity"]
    assert opp.status == "approved"
    assert opp.reviewed_by == sample_admin.id
    assert opp.reviewed_at is not None
    assert opp.source_checked_at is not None


def test_self_approval_is_tagged_in_audit(db_session, sample_admin):
    created = opportunity_service.create(_make_data(), sample_admin)
    opportunity_service.approve(created["opportunity"].id, sample_admin)
    approvals = AuditLog.query.filter_by(action="opportunity_approved").all()
    assert len(approvals) == 1
    assert "self_approval" in approvals[0].meta


def test_reject_requires_reason(db_session, sample_admin):
    created = opportunity_service.create(_make_data(), sample_admin)
    opp = created["opportunity"]
    bad = opportunity_service.reject(opp.id, "   ", sample_admin)
    assert bad["ok"] is False
    good = opportunity_service.reject(opp.id, "Source page was a 404", sample_admin)
    assert good["ok"] is True
    assert good["opportunity"].status == "rejected"
    assert good["opportunity"].rejection_reason == "Source page was a 404"


def test_list_approved_filters(db_session, sample_admin):
    opportunity_service.create(_make_data(slug="a", category="scholarship"), sample_admin)
    opportunity_service.create(_make_data(slug="b", category="internship"), sample_admin)
    for o in Opportunity.query.all():
        opportunity_service.approve(o.id, sample_admin)
    all_approved = opportunity_service.list_approved()
    assert len(all_approved) == 2
    scholarships = opportunity_service.list_approved(category="scholarship")
    assert len(scholarships) == 1
    assert scholarships[0].slug == "a"



# ---------------------------------------------------------------------------
# update() tests — Task 4.2
# ---------------------------------------------------------------------------

import pytest as _pytest
from datetime import date as _date
from app.models import Opportunity as _Opportunity


def _create_and_approve(db_session, sample_admin, **overrides):
    data = _make_data(**overrides)
    created = opportunity_service.create(data, sample_admin)
    assert created["ok"] is True
    opp = created["opportunity"]
    approved = opportunity_service.approve(opp.id, sample_admin)
    assert approved["ok"] is True
    return approved["opportunity"]


def _fields_all_current(opp):
    return {
        "slug": opp.slug,
        "title": opp.title,
        "category": opp.category,
        "summary": opp.summary,
        "description": opp.description,
        "organization": opp.organization,
        "source_url": opp.source_url,
        "deadline": opp.deadline,
        "start_date": opp.start_date,
        "location": opp.location,
        "is_remote": opp.is_remote,
        "eligibility": opp.eligibility,
        "how_to_apply": opp.how_to_apply,
    }


def test_update_pending_stays_pending(db_session, sample_admin):
    created = opportunity_service.create(_make_data(), sample_admin)
    opp = created["opportunity"]
    assert opp.status == "pending"

    result = opportunity_service.update(
        opp.id,
        {"summary": "Updated summary for pending row"},
        sample_admin,
    )
    assert result["ok"] is True
    assert result["reopened"] is False
    assert "summary" in result["changed"]
    assert result["opportunity"].status == "pending"

    audits = AuditLog.query.filter_by(action="opportunity_edited").all()
    assert len(audits) == 1
    assert "summary" in audits[0].meta


def test_update_rejected_returns_to_pending(db_session, sample_admin):
    created = opportunity_service.create(_make_data(), sample_admin)
    opp = created["opportunity"]
    rej = opportunity_service.reject(opp.id, "Not valid source", sample_admin)
    assert rej["ok"] is True
    assert rej["opportunity"].status == "rejected"

    result = opportunity_service.update(
        opp.id,
        {"summary": "Corrected summary after rejection"},
        sample_admin,
    )
    assert result["ok"] is True
    assert result["reopened"] is True
    assert result["opportunity"].status == "pending"
    assert result["opportunity"].rejection_reason is None


@_pytest.mark.parametrize("field,new_value", [
    ("slug", "changed-slug-2026"),
    ("title", "Changed Title 2026"),
    ("category", "internship"),
    ("summary", "Changed summary text"),
    ("description", "Changed long description"),
    ("organization", "Changed Org"),
    ("source_url", "https://example.com/updated-source"),
    ("deadline", _date(2027, 1, 15)),
    ("start_date", _date(2026, 11, 1)),
    ("location", "Lagos, Nigeria"),
    ("is_remote", False),
    ("eligibility", "Updated eligibility text"),
    ("how_to_apply", "Updated how to apply text"),
])
def test_update_approved_any_field_reopens(db_session, sample_admin, field, new_value):
    approved_opp = _create_and_approve(db_session, sample_admin)
    assert approved_opp.status == "approved"
    assert approved_opp.source_checked_at is not None
    assert approved_opp.reviewed_by is not None
    assert approved_opp.reviewed_at is not None

    result = opportunity_service.update(
        approved_opp.id,
        {field: new_value},
        sample_admin,
    )
    assert result["ok"] is True, result
    assert result["reopened"] is True
    assert field in result["changed"]

    refreshed = opportunity_service.db.session.get(_Opportunity, approved_opp.id)
    assert refreshed.status == "pending"
    assert refreshed.source_checked_at is None
    assert refreshed.reviewed_by is None
    assert refreshed.reviewed_at is None

    audits = AuditLog.query.filter_by(action="opportunity_edited").all()
    assert len(audits) == 1
    assert "reopened" in audits[0].meta
    assert "true" in audits[0].meta.lower()


def test_update_approved_identical_submission_does_not_reopen(db_session, sample_admin):
    approved_opp = _create_and_approve(db_session, sample_admin)
    current = _fields_all_current(approved_opp)

    result = opportunity_service.update(approved_opp.id, dict(current), sample_admin)
    assert result["ok"] is True
    assert result["reopened"] is False
    assert result["changed"] == []

    refreshed = opportunity_service.db.session.get(_Opportunity, approved_opp.id)
    assert refreshed.status == "approved"
    assert refreshed.source_checked_at is not None
    assert refreshed.reviewed_by is not None
    assert refreshed.reviewed_at is not None

    audits = AuditLog.query.filter_by(action="opportunity_edited").all()
    assert audits == []


def test_update_ignores_protected_fields(db_session, sample_admin):
    approved_opp = _create_and_approve(db_session, sample_admin)
    orig_reviewed_by = approved_opp.reviewed_by
    orig_reviewed_at = approved_opp.reviewed_at
    orig_checked_at = approved_opp.source_checked_at

    result = opportunity_service.update(
        approved_opp.id,
        {
            "status": "archived",
            "reviewed_by": None,
            "reviewed_at": None,
            "source_checked_at": None,
            "submitted_by": 99999,
            "rejection_reason": "hacked",
            "id": 12345,
        },
        sample_admin,
    )
    assert result["ok"] is True
    assert result["changed"] == []
    assert result["reopened"] is False

    refreshed = opportunity_service.db.session.get(_Opportunity, approved_opp.id)
    assert refreshed.status == "approved"
    assert refreshed.reviewed_by == orig_reviewed_by
    assert refreshed.reviewed_at == orig_reviewed_at
    assert refreshed.source_checked_at == orig_checked_at
    assert refreshed.rejection_reason is None


def test_update_refuses_expired_and_archived(db_session, sample_admin):
    approved_opp = _create_and_approve(db_session, sample_admin)
    approved_opp.status = "expired"
    db_session.commit()

    result = opportunity_service.update(approved_opp.id, {"summary": "x"}, sample_admin)
    assert result["ok"] is False
    assert "expired or archived" in result["error"]

    approved_opp.status = "archived"
    db_session.commit()
    result = opportunity_service.update(approved_opp.id, {"summary": "x"}, sample_admin)
    assert result["ok"] is False
    assert "expired or archived" in result["error"]


def test_update_validates_category_and_url(db_session, sample_admin):
    created = opportunity_service.create(_make_data(), sample_admin)
    opp = created["opportunity"]

    bad_cat = opportunity_service.update(opp.id, {"category": "not-a-category"}, sample_admin)
    assert bad_cat["ok"] is False
    assert "Invalid category" in bad_cat["error"]

    bad_url = opportunity_service.update(opp.id, {"source_url": "ftp://example.com"}, sample_admin)
    assert bad_url["ok"] is False
    assert "source_url" in bad_url["error"]

    blank_title = opportunity_service.update(opp.id, {"title": "   "}, sample_admin)
    assert blank_title["ok"] is False
    assert "title" in blank_title["error"]


def test_update_derives_slug_when_blank(db_session, sample_admin):
    created = opportunity_service.create(_make_data(slug="original-slug"), sample_admin)
    opp = created["opportunity"]

    result = opportunity_service.update(
        opp.id,
        {"slug": "", "title": "Brand New Scholarship"},
        sample_admin,
    )
    assert result["ok"] is True
    refreshed = opportunity_service.db.session.get(_Opportunity, opp.id)
    assert refreshed.slug.startswith("brand-new-scholarship")
    assert refreshed.slug != "original-slug"


def test_update_refuses_duplicate_slug_from_other_row(db_session, sample_admin):
    a = opportunity_service.create(_make_data(slug="slug-a"), sample_admin)["opportunity"]
    b = opportunity_service.create(_make_data(slug="slug-b"), sample_admin)["opportunity"]

    result = opportunity_service.update(b.id, {"slug": "slug-a"}, sample_admin)
    assert result["ok"] is False
    assert "Slug already in use" in result["error"]


def test_update_missing_id(db_session, sample_admin):
    result = opportunity_service.update(99999, {"summary": "x"}, sample_admin)
    assert result["ok"] is False
    assert "not found" in result["error"].lower()


def test_update_bumps_updated_at(db_session, sample_admin):
    created = opportunity_service.create(_make_data(), sample_admin)
    opp = created["opportunity"]
    from datetime import datetime, timezone, timedelta
    opp.updated_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)
    db_session.commit()
    before = opp.updated_at

    opportunity_service.update(opp.id, {"summary": "bump test"}, sample_admin)
    refreshed = opportunity_service.db.session.get(_Opportunity, opp.id)
    assert refreshed.updated_at > before



# ---------------------------------------------------------------------------
# Director review corrections — boolean coercion + slug rules
# ---------------------------------------------------------------------------

from app.services.opportunity_service import _coerce_bool as _svc_coerce_bool
import pytest


@_pytest.mark.parametrize("value,expected", [
    (True, True),
    (False, False),
    ("true", True),
    ("True", True),
    ("TRUE", True),
    ("1", True),
    ("yes", True),
    ("on", True),
    ("false", False),
    ("False", False),
    ("0", False),
    ("no", False),
    ("off", False),
    ("", False),
    (None, False),
    (1, True),
    (0, False),
])
def test_coerce_bool_accepts_expected_inputs(value, expected):
    assert _svc_coerce_bool(value) is expected


@_pytest.mark.parametrize("value", ["maybe", "2", "tru", "y", "n", "yesno", 2, 3.5])
def test_coerce_bool_rejects_unrecognised(value):
    with pytest.raises(ValueError):
        _svc_coerce_bool(value)


def test_create_rejects_invalid_is_remote_string(db_session, sample_admin):
    result = opportunity_service.create(_make_data(is_remote="maybe"), sample_admin)
    assert result["ok"] is False
    assert "is_remote" in result["error"]


def test_create_accepts_string_false_is_remote(db_session, sample_admin):
    result = opportunity_service.create(_make_data(is_remote="false"), sample_admin)
    assert result["ok"] is True
    assert result["opportunity"].is_remote is False


def test_create_accepts_string_true_is_remote(db_session, sample_admin):
    result = opportunity_service.create(_make_data(is_remote="true"), sample_admin)
    assert result["ok"] is True
    assert result["opportunity"].is_remote is True


def test_update_rejects_invalid_is_remote_string(db_session, sample_admin):
    created = opportunity_service.create(_make_data(), sample_admin)
    opp = created["opportunity"]
    result = opportunity_service.update(opp.id, {"is_remote": "maybe"}, sample_admin)
    assert result["ok"] is False
    assert "is_remote" in result["error"]


def test_update_accepts_string_false_is_remote(db_session, sample_admin):
    created = opportunity_service.create(_make_data(is_remote=True), sample_admin)
    opp = created["opportunity"]
    result = opportunity_service.update(opp.id, {"is_remote": "false"}, sample_admin)
    assert result["ok"] is True
    assert result["opportunity"].is_remote is False


def test_update_accepts_string_true_is_remote(db_session, sample_admin):
    created = opportunity_service.create(_make_data(is_remote=False), sample_admin)
    opp = created["opportunity"]
    result = opportunity_service.update(opp.id, {"is_remote": "true"}, sample_admin)
    assert result["ok"] is True
    assert result["opportunity"].is_remote is True


# --- slug rules ---

def test_create_slug_whitespace_normalised(db_session, sample_admin):
    result = opportunity_service.create(_make_data(slug="  My   Slug  "), sample_admin)
    assert result["ok"] is True
    assert result["opportunity"].slug == "my-slug"


def test_create_slug_invalid_chars_normalised(db_session, sample_admin):
    result = opportunity_service.create(
        _make_data(slug="Hello, World! 2026"), sample_admin
    )
    assert result["ok"] is True
    assert result["opportunity"].slug == "hello-world-2026"


def test_create_slug_empty_after_slugify_rejected(db_session, sample_admin):
    result = opportunity_service.create(_make_data(slug="   !!!   "), sample_admin)
    assert result["ok"] is False
    assert "slug" in result["error"].lower()


def test_create_slug_over_max_length_rejected(db_session, sample_admin):
    result = opportunity_service.create(_make_data(slug="a" * 201), sample_admin)
    assert result["ok"] is False
    assert "200" in result["error"]


def test_create_derives_slug_when_blank(db_session, sample_admin):
    result = opportunity_service.create(
        _make_data(slug="", title="My New Scholarship 2026"), sample_admin
    )
    assert result["ok"] is True
    assert result["opportunity"].slug == "my-new-scholarship-2026"


def test_create_supplied_slug_collision_rejected(db_session, sample_admin):
    first = opportunity_service.create(_make_data(slug="shared-slug"), sample_admin)
    assert first["ok"] is True
    second = opportunity_service.create(_make_data(slug="shared-slug"), sample_admin)
    assert second["ok"] is False
    assert "already in use" in second["error"].lower()


def test_create_generated_slug_collision_appends_suffix(db_session, sample_admin):
    first = opportunity_service.create(
        _make_data(slug="", title="Duplicate Title"), sample_admin
    )
    assert first["ok"] is True
    second = opportunity_service.create(
        _make_data(slug="", title="Duplicate Title"), sample_admin
    )
    assert second["ok"] is True
    assert second["opportunity"].slug == "duplicate-title-2"


def test_update_slug_whitespace_normalised(db_session, sample_admin):
    created = opportunity_service.create(_make_data(slug="aaa"), sample_admin)
    opp = created["opportunity"]
    result = opportunity_service.update(opp.id, {"slug": "  New   Slug  "}, sample_admin)
    assert result["ok"] is True
    assert result["opportunity"].slug == "new-slug"


def test_update_slug_invalid_chars_normalised(db_session, sample_admin):
    created = opportunity_service.create(_make_data(slug="aaa"), sample_admin)
    opp = created["opportunity"]
    result = opportunity_service.update(
        opp.id, {"slug": "Hello, World! 2026"}, sample_admin
    )
    assert result["ok"] is True
    assert result["opportunity"].slug == "hello-world-2026"


def test_update_slug_empty_after_slugify_rejected(db_session, sample_admin):
    created = opportunity_service.create(_make_data(slug="aaa"), sample_admin)
    opp = created["opportunity"]
    result = opportunity_service.update(opp.id, {"slug": "   !!!   "}, sample_admin)
    assert result["ok"] is False
    assert "slug" in result["error"].lower()


def test_update_slug_over_max_length_rejected(db_session, sample_admin):
    created = opportunity_service.create(_make_data(slug="aaa"), sample_admin)
    opp = created["opportunity"]
    result = opportunity_service.update(opp.id, {"slug": "a" * 201}, sample_admin)
    assert result["ok"] is False
    assert "200" in result["error"]


def test_update_supplied_slug_collision_with_other_row_rejected(db_session, sample_admin):
    a = opportunity_service.create(_make_data(slug="alpha"), sample_admin)["opportunity"]
    b = opportunity_service.create(_make_data(slug="beta"), sample_admin)["opportunity"]
    result = opportunity_service.update(b.id, {"slug": "alpha"}, sample_admin)
    assert result["ok"] is False
    assert "already in use" in result["error"].lower()


def test_update_own_slug_allowed(db_session, sample_admin):
    a = opportunity_service.create(_make_data(slug="alpha"), sample_admin)["opportunity"]
    result = opportunity_service.update(a.id, {"slug": "alpha", "title": "New Title"}, sample_admin)
    assert result["ok"] is True
    assert result["opportunity"].slug == "alpha"



# ---------------------------------------------------------------------------
# IntegrityError handling and slug fallback tests
# ---------------------------------------------------------------------------

from unittest.mock import patch as _patch
from sqlalchemy.exc import IntegrityError as _IntegrityError


def test_create_concurrent_slug_integrity_error_returns_clean_error(db_session, sample_admin):
    """Simulate the race: pre-check passes, another row lands the same slug
    before our commit. The commit raises IntegrityError; create must catch,
    roll back, and return a clean service error rather than a 500."""
    # Pre-insert a row that will collide at commit time
    existing = opportunity_service.create(
        _make_data(slug="race-slug", title="First"), sample_admin
    )
    assert existing["ok"] is True

    # Patch _normalise_slug inside the service to pretend the pre-check saw nothing
    # while returning the colliding slug.
    from app.services import opportunity_service as svc

    real_normalise = svc._normalise_slug

    def fake_normalise(value, owner_id=None, *, from_title=False):
        # Force the slug to the colliding one regardless of what the pre-check would say
        if not from_title:
            return "race-slug", None
        return real_normalise(value, owner_id=owner_id, from_title=from_title)

    with _patch.object(svc, "_normalise_slug", side_effect=fake_normalise):
        result = opportunity_service.create(
            _make_data(slug="race-slug", title="Second"), sample_admin
        )

    assert result["ok"] is False
    assert "slug" in result["error"].lower()
    assert "already in use" in result["error"].lower()

    # Session is usable after rollback
    assert _Opportunity.query.count() == 1


def test_create_unrelated_integrity_error_propagates(db_session, sample_admin):
    """A non-slug IntegrityError (e.g. FK violation) must not be swallowed."""
    # submitted_by = 99999 violates the FK to users.id (SQLite pragma on)
    with pytest.raises(_IntegrityError):
        opportunity_service.create(
            _make_data(slug="fk-test-slug", title="FK Test"),
            type("FakeActor", (), {"id": 99999})(),
        )


def test_update_concurrent_slug_integrity_error_returns_clean_error(db_session, sample_admin):
    """Simulate a race on update: pre-check sees no collision, another row
    holds the slug at commit time. Update must catch, roll back, and return
    the same clean error shape."""
    a = opportunity_service.create(_make_data(slug="alpha"), sample_admin)["opportunity"]
    b = opportunity_service.create(_make_data(slug="beta"), sample_admin)["opportunity"]

    from app.services import opportunity_service as svc

    real_normalise = svc._normalise_slug

    def fake_normalise(value, owner_id=None, *, from_title=False):
        return "alpha", None

    with _patch.object(svc, "_normalise_slug", side_effect=fake_normalise):
        result = opportunity_service.update(b.id, {"slug": "alpha"}, sample_admin)

    assert result["ok"] is False
    assert "slug" in result["error"].lower()
    assert "already in use" in result["error"].lower()

    # Row b unchanged after rollback
    refreshed = opportunity_service.db.session.get(_Opportunity, b.id)
    assert refreshed.slug == "beta"


def test_derive_slug_removed():
    """The unsafe _derive_slug helper must no longer exist."""
    from app.services import opportunity_service as svc
    assert not hasattr(svc, "_derive_slug")



# ---------------------------------------------------------------------------
# mark_expired tests — Task 4.3
# ---------------------------------------------------------------------------

def test_mark_expired_approved_succeeds_with_audit(db_session, sample_admin):
    approved_opp = _create_and_approve(db_session, sample_admin)
    assert approved_opp.status == "approved"

    result = opportunity_service.mark_expired(approved_opp.id, sample_admin)
    assert result["ok"] is True
    assert result["opportunity"].status == "expired"

    refreshed = opportunity_service.db.session.get(_Opportunity, approved_opp.id)
    assert refreshed.status == "expired"

    audits = AuditLog.query.filter_by(action="opportunity_expired").all()
    assert len(audits) == 1
    assert audits[0].target_id == approved_opp.id
    assert audits[0].actor_id == sample_admin.id


def test_mark_expired_refuses_pending(db_session, sample_admin):
    created = opportunity_service.create(_make_data(), sample_admin)
    opp = created["opportunity"]
    assert opp.status == "pending"

    result = opportunity_service.mark_expired(opp.id, sample_admin)
    assert result["ok"] is False
    assert "Cannot expire" in result["error"]

    refreshed = opportunity_service.db.session.get(_Opportunity, opp.id)
    assert refreshed.status == "pending"
    assert AuditLog.query.filter_by(action="opportunity_expired").count() == 0


def test_mark_expired_refuses_rejected(db_session, sample_admin):
    created = opportunity_service.create(_make_data(), sample_admin)
    opp = created["opportunity"]
    opportunity_service.reject(opp.id, "Not valid", sample_admin)

    result = opportunity_service.mark_expired(opp.id, sample_admin)
    assert result["ok"] is False
    assert "Cannot expire" in result["error"]

    refreshed = opportunity_service.db.session.get(_Opportunity, opp.id)
    assert refreshed.status == "rejected"


def test_mark_expired_refuses_already_expired(db_session, sample_admin):
    approved_opp = _create_and_approve(db_session, sample_admin)
    opportunity_service.mark_expired(approved_opp.id, sample_admin)

    result = opportunity_service.mark_expired(approved_opp.id, sample_admin)
    assert result["ok"] is False
    assert "Cannot expire" in result["error"]
    assert AuditLog.query.filter_by(action="opportunity_expired").count() == 1


def test_mark_expired_refuses_archived(db_session, sample_admin):
    approved_opp = _create_and_approve(db_session, sample_admin)
    approved_opp.status = "archived"
    db_session.commit()

    result = opportunity_service.mark_expired(approved_opp.id, sample_admin)
    assert result["ok"] is False
    assert "Cannot expire" in result["error"]


def test_mark_expired_missing_id(db_session, sample_admin):
    result = opportunity_service.mark_expired(99999, sample_admin)
    assert result["ok"] is False
    assert "not found" in result["error"].lower()



# ---------------------------------------------------------------------------
# audit_service.list_recent tests — Task 4.4
# ---------------------------------------------------------------------------

def test_audit_list_recent_returns_newest_first(db_session, sample_admin):
    from app.services import audit_service

    for i in range(3):
        audit_service.record(
            actor_id=sample_admin.id,
            action="opportunity_created",
            target_type="opportunity",
            target_id=i + 1,
            meta={"n": i},
        )
    db_session.commit()

    entries = audit_service.list_recent(limit=10)
    assert len(entries) == 3
    # newest first: target_id 3, 2, 1 in insertion order
    assert [e.target_id for e in entries] == [3, 2, 1]


def test_audit_list_recent_respects_limit(db_session, sample_admin):
    from app.services import audit_service
    for i in range(5):
        audit_service.record(
            actor_id=sample_admin.id, action="opportunity_created",
            target_type="opportunity", target_id=i + 1, meta=None,
        )
    db_session.commit()

    entries = audit_service.list_recent(limit=2)
    assert len(entries) == 2


def test_audit_list_recent_empty_db(db_session):
    from app.services import audit_service
    assert audit_service.list_recent() == []

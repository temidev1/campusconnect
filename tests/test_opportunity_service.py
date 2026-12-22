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

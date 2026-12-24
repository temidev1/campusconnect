from datetime import datetime, timedelta, timezone

import pytest

from app.extensions import db as _db
from app.models import Opportunity, User
from app.services import admin_service


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _make_user(email, is_admin=False, minutes_ago=0):
    u = User(
        email=email,
        full_name=email.split("@")[0],
        is_admin=is_admin,
    )
    u.set_password("a" * 15)
    u.created_at = _utcnow() - timedelta(minutes=minutes_ago)
    _db.session.add(u)
    _db.session.commit()
    return u


def _make_opportunity(slug, status, submitted_by):
    opp = Opportunity(
        slug=slug,
        title=slug,
        category="scholarship",
        summary="s",
        description="d",
        organization="Org",
        source_url="https://example.com/source",
        is_remote=True,
        status=status,
        submitted_by=submitted_by,
    )
    _db.session.add(opp)
    _db.session.commit()
    return opp


def test_dashboard_counts_empty_db(db_session):
    counts = admin_service.dashboard_counts()
    assert counts == {
        "pending": 0,
        "approved": 0,
        "rejected": 0,
        "expired": 0,
        "archived": 0,
        "users": 0,
    }


def test_dashboard_counts_reflects_rows(db_session):
    admin = _make_user("admin@example.local", is_admin=True)
    _make_user("s1@example.local")
    _make_user("s2@example.local")
    _make_opportunity("p1", "pending", admin.id)
    _make_opportunity("p2", "pending", admin.id)
    _make_opportunity("a1", "approved", admin.id)
    _make_opportunity("r1", "rejected", admin.id)
    _make_opportunity("e1", "expired", admin.id)
    _make_opportunity("x1", "archived", admin.id)

    counts = admin_service.dashboard_counts()
    assert counts == {
        "pending": 2,
        "approved": 1,
        "rejected": 1,
        "expired": 1,
        "archived": 1,
        "users": 3,
    }


def test_list_users_orders_newest_first(db_session):
    _make_user("old@example.local", minutes_ago=60)
    _make_user("mid@example.local", minutes_ago=30)
    _make_user("new@example.local", minutes_ago=0)

    result = admin_service.list_users()
    assert result["total"] == 3
    assert [u.email for u in result["users"]] == [
        "new@example.local",
        "mid@example.local",
        "old@example.local",
    ]


def test_list_users_pagination(db_session):
    for i in range(7):
        _make_user(f"user{i}@example.local", minutes_ago=i)

    page1 = admin_service.list_users(page=1, per_page=3)
    page2 = admin_service.list_users(page=2, per_page=3)
    page3 = admin_service.list_users(page=3, per_page=3)

    assert page1["total"] == 7
    assert page1["pages"] == 3
    assert len(page1["users"]) == 3
    assert len(page2["users"]) == 3
    assert len(page3["users"]) == 1
    # No email repeats across pages
    all_emails = {u.email for u in page1["users"] + page2["users"] + page3["users"]}
    assert len(all_emails) == 7


def test_list_users_page_beyond_last(db_session):
    for i in range(3):
        _make_user(f"u{i}@example.local")

    result = admin_service.list_users(page=99, per_page=10)
    assert result["users"] == []
    assert result["total"] == 3
    assert result["pages"] == 1
    assert result["page"] == 99


def test_list_users_invalid_page_and_per_page(db_session):
    _make_user("a@example.local")
    result = admin_service.list_users(page=0, per_page=0)
    assert result["page"] == 1
    assert result["per_page"] == 50

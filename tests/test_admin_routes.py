import re

import pytest

from app import create_app
from app.extensions import db as _db
from app.models import Opportunity, User
from app.services import opportunity_service


@pytest.fixture
def admin_app(monkeypatch):
    monkeypatch.setenv("APP_ENV", "testing")
    app = create_app()
    app.config["TESTING"] = True
    with app.app_context():
        _db.create_all()
        yield app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture
def client(admin_app):
    return admin_app.test_client()


def _make_admin(admin_app, email="admin@example.com", pw="a" * 15, is_admin=True):
    with admin_app.app_context():
        u = User(email=email, full_name="Admin" if is_admin else "Student", is_admin=is_admin)
        u.set_password(pw)
        _db.session.add(u)
        _db.session.commit()
        return u.id


def _login(client, email, pw):
    r = client.post("/auth/login", data={"email": email, "password": pw}, follow_redirects=False)
    assert r.status_code == 302, (
        f"login failed for {email}: status={r.status_code} body={r.data[:300]!r}"
    )
    return r


def _make_data(**overrides):
    data = {
        "slug": "test-2026",
        "title": "Test Title",
        "category": "scholarship",
        "summary": "s",
        "description": "d",
        "organization": "Org",
        "source_url": "https://example.com/x",
        "is_remote": True,
    }
    data.update(overrides)
    return data


def test_admin_index_anonymous_redirects(client):
    r = client.get("/admin/", follow_redirects=False)
    assert r.status_code == 302
    assert "/auth/login" in r.headers["Location"]


def test_admin_index_non_admin_403(admin_app, client):
    _make_admin(admin_app, email="student@example.com", is_admin=False)
    _login(client, "student@example.com", "a" * 15)
    assert client.get("/admin/").status_code == 403


def test_admin_index_admin_200(admin_app, client):
    _make_admin(admin_app, email="admin@example.com", is_admin=True)
    _login(client, "admin@example.com", "a" * 15)
    r = client.get("/admin/")
    assert r.status_code == 200
    assert b"Admin dashboard" in r.data


def test_admin_opportunities_list_admin_200(admin_app, client):
    _make_admin(admin_app, is_admin=True)
    _login(client, "admin@example.com", "a" * 15)
    r = client.get("/admin/opportunities")
    assert r.status_code == 200


def test_admin_opportunity_new_form_200(admin_app, client):
    _make_admin(admin_app, is_admin=True)
    _login(client, "admin@example.com", "a" * 15)
    assert client.get("/admin/opportunities/new").status_code == 200


def test_admin_create_opportunity_happy(admin_app, client):
    _make_admin(admin_app, is_admin=True)
    _login(client, "admin@example.com", "a" * 15)
    r = client.post(
        "/admin/opportunities/new",
        data={
            "title": "New Opp", "slug": "", "category": "scholarship",
            "summary": "sum", "description": "desc", "organization": "Org",
            "source_url": "https://example.com/z",
            "is_remote": "y",
        },
        follow_redirects=False,
    )
    assert r.status_code == 302
    with admin_app.app_context():
        assert Opportunity.query.count() == 1
        assert Opportunity.query.first().status == "pending"


def test_admin_approve_route(admin_app, client):
    _make_admin(admin_app, is_admin=True)
    _login(client, "admin@example.com", "a" * 15)
    client.post("/admin/opportunities/new", data={
        "title": "Approve Me", "slug": "", "category": "scholarship",
        "summary": "sum", "description": "desc", "organization": "Org",
        "source_url": "https://example.com/z",
        "is_remote": "y",
    }, follow_redirects=False)
    with admin_app.app_context():
        opp_id = Opportunity.query.first().id
    r = client.post(f"/admin/opportunities/{opp_id}/approve", follow_redirects=False)
    assert r.status_code == 302
    with admin_app.app_context():
        assert _db.session.get(Opportunity, opp_id).status == "approved"


def test_admin_reject_requires_reason(admin_app, client):
    _make_admin(admin_app, is_admin=True)
    _login(client, "admin@example.com", "a" * 15)
    client.post("/admin/opportunities/new", data={
        "title": "Reject Me", "slug": "", "category": "scholarship",
        "summary": "s", "description": "d", "organization": "O",
        "source_url": "https://example.com/x",
    }, follow_redirects=False)
    with admin_app.app_context():
        opp_id = Opportunity.query.first().id
    r = client.post(f"/admin/opportunities/{opp_id}/reject", data={"reason": "  "}, follow_redirects=True)
    assert r.status_code == 200
    with admin_app.app_context():
        assert _db.session.get(Opportunity, opp_id).status == "pending"


def test_admin_reject_happy(admin_app, client):
    _make_admin(admin_app, is_admin=True)
    _login(client, "admin@example.com", "a" * 15)
    client.post("/admin/opportunities/new", data={
        "title": "Reject Me", "slug": "", "category": "scholarship",
        "summary": "s", "description": "d", "organization": "O",
        "source_url": "https://example.com/x",
    }, follow_redirects=False)
    with admin_app.app_context():
        opp_id = Opportunity.query.first().id
    r = client.post(f"/admin/opportunities/{opp_id}/reject", data={"reason": "Bad source"}, follow_redirects=True)
    assert r.status_code == 200
    with admin_app.app_context():
        assert _db.session.get(Opportunity, opp_id).status == "rejected"


def test_admin_expire_route(admin_app, client):
    _make_admin(admin_app, is_admin=True)
    _login(client, "admin@example.com", "a" * 15)
    client.post("/admin/opportunities/new", data={
        "title": "Expire Me", "slug": "", "category": "scholarship",
        "summary": "s", "description": "d", "organization": "O",
        "source_url": "https://example.com/x",
    }, follow_redirects=False)
    with admin_app.app_context():
        opp_id = Opportunity.query.first().id
    client.post(f"/admin/opportunities/{opp_id}/approve", follow_redirects=False)
    r = client.post(f"/admin/opportunities/{opp_id}/expire", follow_redirects=False)
    assert r.status_code == 302
    with admin_app.app_context():
        assert _db.session.get(Opportunity, opp_id).status == "expired"


def test_admin_audit_route_200(admin_app, client):
    _make_admin(admin_app, is_admin=True)
    _login(client, "admin@example.com", "a" * 15)
    r = client.get("/admin/audit")
    assert r.status_code == 200


def test_admin_users_route_200(admin_app, client):
    _make_admin(admin_app, is_admin=True)
    _login(client, "admin@example.com", "a" * 15)
    r = client.get("/admin/users")
    assert r.status_code == 200


def test_admin_edit_reopens_approved(admin_app, client):
    _make_admin(admin_app, is_admin=True)
    _login(client, "admin@example.com", "a" * 15)
    client.post("/admin/opportunities/new", data={
        "title": "Edit Me", "slug": "", "category": "scholarship",
        "summary": "s", "description": "d", "organization": "O",
        "source_url": "https://example.com/x",
    }, follow_redirects=False)
    with admin_app.app_context():
        opp_id = Opportunity.query.first().id
    client.post(f"/admin/opportunities/{opp_id}/approve", follow_redirects=False)

    r = client.post(f"/admin/opportunities/{opp_id}/edit", data={
        "title": "Edit Me", "slug": "", "category": "scholarship",
        "summary": "changed summary", "description": "d", "organization": "O",
        "source_url": "https://example.com/x",
    }, follow_redirects=True)
    assert r.status_code == 200
    with admin_app.app_context():
        assert _db.session.get(Opportunity, opp_id).status == "pending"

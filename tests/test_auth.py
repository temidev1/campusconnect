import re

import pytest

from app import create_app
from app.extensions import db as _db
from app.models import User


@pytest.fixture
def auth_app(monkeypatch):
    monkeypatch.setenv("APP_ENV", "testing")
    app = create_app()
    app.config["TESTING"] = True
    with app.app_context():
        _db.create_all()
        yield app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture
def client(auth_app):
    return auth_app.test_client()


def _register_payload(**overrides):
    data = {
        "email": "student@example.com",
        "full_name": "Test Student",
        "password": "a" * 15,
        "confirm_password": "a" * 15,
        "university": "",
        "level": "",
    }
    data.update(overrides)
    return data


def test_register_creates_user_and_hashes_password(auth_app, client):
    r = client.post("/auth/register", data=_register_payload(), follow_redirects=True)
    assert r.status_code == 200
    assert b"Account created" in r.data or b"Log in" in r.data

    with auth_app.app_context():
        user = User.query.filter_by(email="student@example.com").first()
        assert user is not None
        assert user.password_hash != "a" * 15
        assert user.check_password("a" * 15) is True
        assert user.is_admin is False


def test_register_normalises_email_lowercase(auth_app, client):
    client.post(
        "/auth/register",
        data=_register_payload(email="Student@Example.COM"),
        follow_redirects=True,
    )
    with auth_app.app_context():
        user = User.query.filter_by(email="student@example.com").first()
        assert user is not None


def test_register_rejects_short_password(client):
    r = client.post(
        "/auth/register",
        data=_register_payload(password="a" * 14, confirm_password="a" * 14),
        follow_redirects=True,
    )
    assert b"Password must be 15 to 128 characters." in r.data


def test_register_rejects_duplicate_email(client):
    client.post("/auth/register", data=_register_payload(), follow_redirects=True)
    r = client.post("/auth/register", data=_register_payload(), follow_redirects=True)
    assert b"already registered" in r.data


def test_login_success_sets_last_login(auth_app, client):
    client.post("/auth/register", data=_register_payload(), follow_redirects=True)
    r = client.post(
        "/auth/login",
        data={"email": "student@example.com", "password": "a" * 15},
        follow_redirects=False,
    )
    assert r.status_code == 302
    with auth_app.app_context():
        user = User.query.filter_by(email="student@example.com").first()
        assert user.last_login_at is not None


def test_inactive_user_cannot_login(auth_app, client):
    with auth_app.app_context():
        u = User(email="inactive@example.com", full_name="Inactive", is_active=False)
        u.set_password("a" * 15)
        _db.session.add(u)
        _db.session.commit()

    r = client.post(
        "/auth/login",
        data={"email": "inactive@example.com", "password": "a" * 15},
        follow_redirects=True,
    )
    assert b"This account is inactive." in r.data


def test_logout_post_logs_out(auth_app, client):
    client.post("/auth/register", data=_register_payload(), follow_redirects=True)
    client.post(
        "/auth/login",
        data={"email": "student@example.com", "password": "a" * 15},
        follow_redirects=True,
    )
    r = client.post("/auth/logout", follow_redirects=True)
    assert r.status_code == 200
    r2 = client.get("/auth/login", follow_redirects=False)
    assert r2.status_code == 200


def test_logout_get_method_not_allowed(client):
    r = client.get("/auth/logout")
    assert r.status_code == 405


def test_logout_requires_login(client):
    r = client.post("/auth/logout", follow_redirects=False)
    assert r.status_code == 302
    assert "/auth/login" in r.headers["Location"]


def test_csrf_required_when_enabled(auth_app):
    auth_app.config["WTF_CSRF_ENABLED"] = True
    c = auth_app.test_client()
    r = c.post("/auth/register", data=_register_payload())
    assert r.status_code == 400


def test_csrf_token_accepted_when_enabled(auth_app):
    auth_app.config["WTF_CSRF_ENABLED"] = True
    c = auth_app.test_client()
    page = c.get("/auth/register")
    html = page.get_data(as_text=True)

    pattern = r'name="csrf_token"[^>]*value="([^"]+)"'
    m = re.search(pattern, html)
    if m is None:
        pattern_alt = r'value="([^"]+)"[^>]*name="csrf_token"'
        m = re.search(pattern_alt, html)
    assert m is not None, "csrf_token hidden input not found in register page"
    token = m.group(1)

    payload = _register_payload()
    payload["csrf_token"] = token
    r = c.post("/auth/register", data=payload, follow_redirects=False)
    assert r.status_code == 302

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


def _make_user(auth_app, email="student@example.com", password="a" * 15, is_admin=False):
    with auth_app.app_context():
        u = User(
            email=email,
            full_name="Test Student",
            university="Test University",
            level="300",
            is_admin=is_admin,
        )
        u.set_password(password)
        _db.session.add(u)
        _db.session.commit()
        return u.id


def _login(client, email="student@example.com", password="a" * 15):
    return client.post(
        "/auth/login",
        data={"email": email, "password": password},
        follow_redirects=False,
    )


def _csrf_token_for_form(html, submit_name):
    """Find the csrf_token hidden input belonging to the form whose submit
    input has name=submit_name. Both forms on /profile/edit render a
    session CSRF token; this finds the token inside the matching form block."""
    # Split on <form ...> ... </form>
    for block in re.findall(r"<form\b.*?</form>", html, flags=re.DOTALL):
        if f'name="{submit_name}"' in block:
            m = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', block)
            if m is None:
                m = re.search(r'value="([^"]+)"[^>]*name="csrf_token"', block)
            if m:
                return m.group(1)
    return None


# ---------- Profile ----------

def test_profile_requires_login(client):
    r = client.get("/profile", follow_redirects=False)
    assert r.status_code == 302
    loc = r.headers["Location"]
    assert "/auth/login" in loc
    assert "next=%2Fprofile" in loc or "next=/profile" in loc


def test_profile_view_shows_user_fields(auth_app, client):
    _make_user(auth_app)
    _login(client)
    r = client.get("/profile")
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert "student@example.com" in body
    assert "Test Student" in body
    assert "Test University" in body
    assert "300" in body


def test_profile_edit_updates_fields(auth_app, client):
    _make_user(auth_app)
    _login(client)
    r = client.post(
        "/profile/edit",
        data={
            "full_name": "Updated Name",
            "university": "New University",
            "level": "400",
            "submit_profile": "Save changes",
        },
        follow_redirects=False,
    )
    assert r.status_code == 302
    assert "/profile" in r.headers["Location"]

    with auth_app.app_context():
        u = User.query.filter_by(email="student@example.com").first()
        assert u.full_name == "Updated Name"
        assert u.university == "New University"
        assert u.level == "400"


def test_profile_edit_requires_full_name(auth_app, client):
    _make_user(auth_app)
    _login(client)
    r = client.post(
        "/profile/edit",
        data={
            "full_name": "",
            "university": "Should Not Apply",
            "level": "400",
            "submit_profile": "Save changes",
        },
        follow_redirects=True,
    )
    assert r.status_code == 200

    with auth_app.app_context():
        u = User.query.filter_by(email="student@example.com").first()
        assert u.full_name == "Test Student"
        assert u.university == "Test University"


# ---------- Password ----------

def test_password_change_requires_correct_current_password(auth_app, client):
    _make_user(auth_app)
    _login(client)
    r = client.post(
        "/profile/edit",
        data={
            "full_name": "Test Student",
            "university": "Test University",
            "level": "300",
            "current_password": "wrongpasswordxxxx",
            "new_password": "b" * 15,
            "confirm_new_password": "b" * 15,
            "submit_password": "Change password",
        },
        follow_redirects=True,
    )
    assert r.status_code == 200
    assert b"Current password is incorrect." in r.data

    with auth_app.app_context():
        u = User.query.filter_by(email="student@example.com").first()
        assert u.check_password("a" * 15) is True
        assert u.check_password("b" * 15) is False


def test_password_change_success(auth_app, client):
    _make_user(auth_app)
    _login(client)
    r = client.post(
        "/profile/edit",
        data={
            "full_name": "Test Student",
            "university": "Test University",
            "level": "300",
            "current_password": "a" * 15,
            "new_password": "b" * 15,
            "confirm_new_password": "b" * 15,
            "submit_password": "Change password",
        },
        follow_redirects=False,
    )
    assert r.status_code == 302
    assert "/profile" in r.headers["Location"]

    with auth_app.app_context():
        u = User.query.filter_by(email="student@example.com").first()
        assert u.check_password("b" * 15) is True
        assert u.check_password("a" * 15) is False


def test_password_change_rejects_short_new_password(auth_app, client):
    _make_user(auth_app)
    _login(client)
    r = client.post(
        "/profile/edit",
        data={
            "full_name": "Test Student",
            "university": "Test University",
            "level": "300",
            "current_password": "a" * 15,
            "new_password": "c" * 14,
            "confirm_new_password": "c" * 14,
            "submit_password": "Change password",
        },
        follow_redirects=True,
    )
    assert b"Password must be 15 to 128 characters." in r.data

    with auth_app.app_context():
        u = User.query.filter_by(email="student@example.com").first()
        assert u.check_password("a" * 15) is True


# ---------- Admin ----------

def test_admin_redirects_anonymous_to_login_with_next(client):
    r = client.get("/admin/", follow_redirects=False)
    assert r.status_code == 302
    loc = r.headers["Location"]
    assert "/auth/login" in loc
    assert "next=" in loc


def test_admin_denies_non_admin_with_403(auth_app, client):
    _make_user(auth_app, is_admin=False)
    _login(client)
    r = client.get("/admin/")
    assert r.status_code == 403


def test_admin_allows_admin(auth_app, client):
    _make_user(auth_app, is_admin=True)
    _login(client)
    r = client.get("/admin/")
    assert r.status_code == 200
    assert b"Admin dashboard" in r.data


# ---------- CSRF ----------

def test_profile_edit_csrf_required(auth_app, client):
    _make_user(auth_app)
    _login(client)
    auth_app.config["WTF_CSRF_ENABLED"] = True
    r = client.post(
        "/profile/edit",
        data={
            "full_name": "No CSRF",
            "university": "",
            "level": "",
            "submit_profile": "Save changes",
        },
    )
    assert r.status_code == 400

    with auth_app.app_context():
        u = User.query.filter_by(email="student@example.com").first()
        assert u.full_name == "Test Student"


def test_profile_edit_csrf_accepted(auth_app, client):
    _make_user(auth_app)
    _login(client)
    auth_app.config["WTF_CSRF_ENABLED"] = True
    page = client.get("/profile/edit")
    html = page.get_data(as_text=True)
    token = _csrf_token_for_form(html, "submit_profile")
    assert token, "csrf_token for profile form not found"

    r = client.post(
        "/profile/edit",
        data={
            "csrf_token": token,
            "full_name": "CSRF OK",
            "university": "Test University",
            "level": "300",
            "submit_profile": "Save changes",
        },
        follow_redirects=False,
    )
    assert r.status_code == 302

    with auth_app.app_context():
        u = User.query.filter_by(email="student@example.com").first()
        assert u.full_name == "CSRF OK"


def test_password_change_csrf_required(auth_app, client):
    _make_user(auth_app)
    _login(client)
    auth_app.config["WTF_CSRF_ENABLED"] = True
    r = client.post(
        "/profile/edit",
        data={
            "full_name": "Test Student",
            "university": "Test University",
            "level": "300",
            "current_password": "a" * 15,
            "new_password": "b" * 15,
            "confirm_new_password": "b" * 15,
            "submit_password": "Change password",
        },
    )
    assert r.status_code == 400

    with auth_app.app_context():
        u = User.query.filter_by(email="student@example.com").first()
        assert u.check_password("a" * 15) is True


def test_password_change_csrf_accepted(auth_app, client):
    _make_user(auth_app)
    _login(client)
    auth_app.config["WTF_CSRF_ENABLED"] = True
    page = client.get("/profile/edit")
    html = page.get_data(as_text=True)
    token = _csrf_token_for_form(html, "submit_password")
    assert token, "csrf_token for password form not found"

    r = client.post(
        "/profile/edit",
        data={
            "csrf_token": token,
            "full_name": "Test Student",
            "university": "Test University",
            "level": "300",
            "current_password": "a" * 15,
            "new_password": "b" * 15,
            "confirm_new_password": "b" * 15,
            "submit_password": "Change password",
        },
        follow_redirects=False,
    )
    assert r.status_code == 302

    with auth_app.app_context():
        u = User.query.filter_by(email="student@example.com").first()
        assert u.check_password("b" * 15) is True

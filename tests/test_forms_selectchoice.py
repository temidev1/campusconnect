import warnings

import pytest
from flask import Flask

from app.forms import (
    ChangePasswordForm,
    LoginForm,
    LogoutForm,
    ProfileForm,
    RegisterForm,
)
from app.extensions import db as _db
from app.models import User


@pytest.fixture
def form_app(monkeypatch):
    # Minimal Flask app so FlaskForm has a SECRET_KEY and request context.
    monkeypatch.setenv("APP_ENV", "testing")
    app = Flask(__name__)
    app.config["SECRET_KEY"] = "test-secret-key"
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    _db.init_app(app)
    with app.app_context():
        _db.create_all()
        yield app
        _db.session.remove()
        _db.drop_all()


def test_register_form_no_selectfield_deprecation(form_app):
    with form_app.test_request_context("/"):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            form = RegisterForm()
            html = str(form.level())

    deprecations = [
        w for w in caught if issubclass(w.category, DeprecationWarning)
    ]
    select_deprecations = [
        w for w in deprecations if "SelectField" in str(w.message) or "SelectChoice" in str(w.message)
    ]
    assert select_deprecations == [], (
        f"Unexpected SelectField deprecation warnings: {select_deprecations}"
    )
    # The rendered control must still produce option tags for each level
    assert "<option" in html
    assert "100 Level" in html
    assert "alumni" in html.lower() or "Alumni" in html


def test_profile_form_no_selectfield_deprecation(form_app):
    with form_app.test_request_context("/"):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            form = ProfileForm()
            html = str(form.level())

    select_deprecations = [
        w for w in caught
        if issubclass(w.category, DeprecationWarning)
        and ("SelectField" in str(w.message) or "SelectChoice" in str(w.message))
    ]
    assert select_deprecations == [], (
        f"Unexpected SelectField deprecation warnings: {select_deprecations}"
    )
    assert "<option" in html
    assert "100 Level" in html


def test_all_forms_construct_without_error(form_app):
    with form_app.test_request_context("/"):
        # Every form should construct cleanly in a request context
        RegisterForm()
        LoginForm()
        LogoutForm()
        ProfileForm()
        ChangePasswordForm()


def test_level_choices_are_selectchoice_instances():
    from wtforms.fields.choices import SelectChoice
    from app.forms import LEVEL_CHOICES

    assert len(LEVEL_CHOICES) == 7
    for choice in LEVEL_CHOICES:
        assert isinstance(choice, SelectChoice), (
            f"Expected SelectChoice, got {type(choice)}: {choice!r}"
        )

import os

import pytest
from click.testing import CliRunner

from app import create_app
from app.cli import bootstrap_admin
from app.extensions import db as _db
from app.models import User


def _make_app(monkeypatch, env_name, testing_flag=False):
    monkeypatch.setenv("APP_ENV", env_name)
    # Isolate bootstrap tests from the real instance/app.db. Config classes
    # read DATABASE_URL at import time, so overriding the class attribute
    # before create_app() is the only way to keep these tests off the file DB.
    from config import CONFIGS
    cfg_cls = CONFIGS[env_name]
    monkeypatch.setattr(
        cfg_cls,
        "SQLALCHEMY_DATABASE_URI",
        "sqlite:///:memory:",
        raising=False,
    )
    app = create_app()
    app.config["TESTING"] = testing_flag
    return app


@pytest.fixture
def prod_app(monkeypatch):
    app = _make_app(monkeypatch, "production", testing_flag=False)
    with app.app_context():
        _db.create_all()
        yield app
        _db.session.remove()
        _db.drop_all()


def _set_bootstrap_env(monkeypatch, email="admin@example.local",
                       password="a" * 15, name=None):
    monkeypatch.setenv("ADMIN_BOOTSTRAP_EMAIL", email)
    monkeypatch.setenv("ADMIN_BOOTSTRAP_PASSWORD", password)
    if name is not None:
        monkeypatch.setenv("ADMIN_BOOTSTRAP_NAME", name)
    else:
        monkeypatch.delenv("ADMIN_BOOTSTRAP_NAME", raising=False)


def test_bootstrap_refuses_in_development(monkeypatch):
    app = _make_app(monkeypatch, "development")
    _set_bootstrap_env(monkeypatch)
    with app.app_context():
        _db.create_all()
        try:
            runner = CliRunner()
            result = runner.invoke(bootstrap_admin)
            assert result.exit_code != 0
            assert "APP_ENV=production" in result.output
            assert User.query.filter_by(is_admin=True).count() == 0
        finally:
            _db.session.remove()
            _db.drop_all()


def test_bootstrap_refuses_in_testing(monkeypatch):
    app = _make_app(monkeypatch, "testing", testing_flag=True)
    _set_bootstrap_env(monkeypatch)
    with app.app_context():
        _db.create_all()
        try:
            runner = CliRunner()
            result = runner.invoke(bootstrap_admin)
            assert result.exit_code != 0
            assert "APP_ENV=production" in result.output
            assert User.query.filter_by(is_admin=True).count() == 0
        finally:
            _db.session.remove()
            _db.drop_all()


def test_bootstrap_refuses_when_testing_flag_true_in_production(monkeypatch):
    app = _make_app(monkeypatch, "production", testing_flag=True)
    _set_bootstrap_env(monkeypatch)
    with app.app_context():
        _db.create_all()
        try:
            runner = CliRunner()
            result = runner.invoke(bootstrap_admin)
            assert result.exit_code != 0
            assert "TESTING is true" in result.output
            assert User.query.filter_by(is_admin=True).count() == 0
        finally:
            _db.session.remove()
            _db.drop_all()


def test_bootstrap_noop_when_env_missing(monkeypatch):
    app = _make_app(monkeypatch, "production", testing_flag=False)
    monkeypatch.delenv("ADMIN_BOOTSTRAP_EMAIL", raising=False)
    monkeypatch.delenv("ADMIN_BOOTSTRAP_PASSWORD", raising=False)
    with app.app_context():
        _db.create_all()
        try:
            runner = CliRunner()
            result = runner.invoke(bootstrap_admin)
            assert result.exit_code != 0
            assert "must be set" in result.output
            assert User.query.filter_by(is_admin=True).count() == 0
        finally:
            _db.session.remove()
            _db.drop_all()


def test_bootstrap_creates_admin_in_production(prod_app, monkeypatch):
    _set_bootstrap_env(monkeypatch)
    with prod_app.app_context():
        runner = CliRunner()
        result = runner.invoke(bootstrap_admin)
        assert result.exit_code == 0, result.output
        assert "Bootstrap admin created" in result.output
        assert "a" * 15 not in result.output  # password never logged
        u = User.query.filter_by(email="admin@example.local").first()
        assert u is not None
        assert u.is_admin is True
        assert u.full_name == "Administrator"
        assert u.check_password("a" * 15) is True


def test_bootstrap_uses_custom_name(prod_app, monkeypatch):
    _set_bootstrap_env(monkeypatch, name="Custom Name")
    with prod_app.app_context():
        runner = CliRunner()
        result = runner.invoke(bootstrap_admin)
        assert result.exit_code == 0, result.output
        u = User.query.filter_by(email="admin@example.local").first()
        assert u is not None
        assert u.full_name == "Custom Name"


def test_bootstrap_idempotent_when_admin_exists(prod_app, monkeypatch):
    _set_bootstrap_env(monkeypatch)
    with prod_app.app_context():
        runner = CliRunner()
        first = runner.invoke(bootstrap_admin)
        assert first.exit_code == 0
        second = runner.invoke(bootstrap_admin)
        assert second.exit_code == 0
        assert "already exists" in second.output
        assert User.query.filter_by(is_admin=True).count() == 1


def test_bootstrap_skips_short_password(prod_app, monkeypatch):
    _set_bootstrap_env(monkeypatch, password="a" * 14)
    with prod_app.app_context():
        runner = CliRunner()
        result = runner.invoke(bootstrap_admin)
        assert result.exit_code != 0
        assert "15 to 128" in result.output
        assert User.query.filter_by(is_admin=True).count() == 0


def test_bootstrap_skips_overlong_password(prod_app, monkeypatch):
    _set_bootstrap_env(monkeypatch, password="a" * 129)
    with prod_app.app_context():
        runner = CliRunner()
        result = runner.invoke(bootstrap_admin)
        assert result.exit_code != 0
        assert "15 to 128" in result.output
        assert User.query.filter_by(is_admin=True).count() == 0


def test_bootstrap_skips_duplicate_email_non_admin(prod_app, monkeypatch):
    with prod_app.app_context():
        u = User(email="admin@example.local", full_name="Normal User", is_admin=False)
        u.set_password("a" * 15)
        _db.session.add(u)
        _db.session.commit()
    _set_bootstrap_env(monkeypatch)
    with prod_app.app_context():
        runner = CliRunner()
        result = runner.invoke(bootstrap_admin)
        assert result.exit_code != 0
        assert "already registered" in result.output
        assert User.query.filter_by(is_admin=True).count() == 0
        u = User.query.filter_by(email="admin@example.local").first()
        assert u.is_admin is False


def test_bootstrap_validates_email_format(prod_app, monkeypatch):
    _set_bootstrap_env(monkeypatch, email="not-an-email")
    with prod_app.app_context():
        runner = CliRunner()
        result = runner.invoke(bootstrap_admin)
        assert result.exit_code != 0
        assert "not a valid email" in result.output
        assert User.query.filter_by(is_admin=True).count() == 0


def test_bootstrap_validates_email_and_name_lengths(prod_app, monkeypatch):
    long_email = ("a" * 121) + "@example.com"
    _set_bootstrap_env(monkeypatch, email=long_email)
    with prod_app.app_context():
        runner = CliRunner()
        result = runner.invoke(bootstrap_admin)
        assert result.exit_code != 0
        assert "not a valid email" in result.output

    _set_bootstrap_env(monkeypatch, name="n" * 121)
    with prod_app.app_context():
        runner = CliRunner()
        result = runner.invoke(bootstrap_admin)
        assert result.exit_code != 0
        assert "120 characters" in result.output


def test_bootstrap_does_not_swallow_operational_error(monkeypatch):
    app = _make_app(monkeypatch, "production", testing_flag=False)
    _set_bootstrap_env(monkeypatch)
    # No create_all(): tables missing. Run inside an app context without
    # creating the schema. The command must not silently succeed.
    with app.app_context():
        runner = CliRunner()
        result = runner.invoke(bootstrap_admin)
        # OperationalError is raised and not swallowed; CliRunner captures
        # it as exit_code != 0 with an exception. Assert either an exception
        # or non-zero exit that is not a normal ClickException from our guards.
        assert result.exit_code != 0
        assert result.exception is not None
        assert "OperationalError" in repr(result.exception) or "no such table" in str(result.exception)


def test_procfile_contains_chained_start_command():
    with open("Procfile", "r", encoding="utf-8") as f:
        line = f.read().strip()
    assert line == (
        "web: flask --app wsgi db upgrade "
        "&& flask --app wsgi bootstrap-admin "
        "&& gunicorn wsgi:app"
    )

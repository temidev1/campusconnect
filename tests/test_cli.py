import pytest
from click.testing import CliRunner

from app import create_app
from app.cli import create_admin
from app.extensions import db as _db
from app.models import User


@pytest.fixture
def cli_app(monkeypatch):
    monkeypatch.setenv("APP_ENV", "testing")
    app = create_app()
    with app.app_context():
        _db.create_all()
        yield app
        _db.session.remove()
        _db.drop_all()


def test_create_admin_creates_user(cli_app):
    runner = CliRunner()
    result = runner.invoke(
        create_admin,
        [
            "--email", "admin@example.local",
            "--full-name", "Test Admin",
            "--password", "a" * 15,
        ],
    )
    assert result.exit_code == 0, result.output
    assert "Created admin" in result.output
    with cli_app.app_context():
        u = User.query.filter_by(email="admin@example.local").first()
        assert u is not None
        assert u.is_admin is True
        assert u.check_password("a" * 15) is True


def test_create_admin_rejects_short_password(cli_app):
    runner = CliRunner()
    result = runner.invoke(
        create_admin,
        [
            "--email", "admin2@example.local",
            "--full-name", "Short",
            "--password", "short",
        ],
    )
    assert result.exit_code != 0
    assert "Password must be 15 to 128 characters" in result.output


def test_create_admin_refuses_second_admin_without_force(cli_app):
    runner = CliRunner()
    runner.invoke(
        create_admin,
        ["--email", "a1@example.local", "--full-name", "A1", "--password", "a" * 15],
    )
    result = runner.invoke(
        create_admin,
        ["--email", "a2@example.local", "--full-name", "A2", "--password", "a" * 15],
    )
    assert result.exit_code != 0
    assert "already exists" in result.output
    with cli_app.app_context():
        assert User.query.filter_by(is_admin=True).count() == 1


def test_create_admin_force_allows_second_admin(cli_app):
    runner = CliRunner()
    runner.invoke(
        create_admin,
        ["--email", "a1@example.local", "--full-name", "A1", "--password", "a" * 15],
    )
    result = runner.invoke(
        create_admin,
        [
            "--force",
            "--email", "a2@example.local",
            "--full-name", "A2",
            "--password", "a" * 15,
        ],
    )
    assert result.exit_code == 0, result.output
    with cli_app.app_context():
        assert User.query.filter_by(is_admin=True).count() == 2


def test_create_admin_rejects_duplicate_email(cli_app):
    runner = CliRunner()
    runner.invoke(
        create_admin,
        ["--email", "dup@example.local", "--full-name", "Dup", "--password", "a" * 15],
    )
    result = runner.invoke(
        create_admin,
        [
            "--force",
            "--email", "dup@example.local",
            "--full-name", "Dup2",
            "--password", "a" * 15,
        ],
    )
    assert result.exit_code != 0
    assert "already registered" in result.output

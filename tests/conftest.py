import pytest
from flask import Flask
from db import db as _db
from app.models import User, Opportunity, Bookmark, AuditLog
from config import Config


@pytest.fixture
def app():
    app = Flask(__name__, instance_relative_config=True)
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["TESTING"] = True
    app.config["SECRET_KEY"] = "test-secret"
    _db.init_app(app)

    with app.app_context():
        _db.create_all()
        yield app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture
def db_session(app):
    from db import db as db_obj
    return db_obj.session


@pytest.fixture
def sample_admin(db_session):
    admin = User(
        email="admin@example.local",
        full_name="Test Admin",
        is_admin=True,
    )
    admin.set_password("testpassword123")
    db_session.add(admin)
    db_session.commit()
    return admin


@pytest.fixture
def sample_opportunity(db_session, sample_admin):
    from datetime import date
    opp = Opportunity(
        slug="test-scholarship-2026",
        title="Test Scholarship 2026",
        category="scholarship",
        summary="A valid test opportunity for pytest.",
        description="Full description for testing.",
        organization="Test Org",
        source_url="https://example.com/source",
        source_checked_at=None,
        deadline=date(2026, 12, 31),
        is_remote=True,
        status="approved",
        submitted_by=sample_admin.id,
        reviewed_by=sample_admin.id,
        reviewed_at=None,
    )
    db_session.add(opp)
    db_session.commit()
    return opp

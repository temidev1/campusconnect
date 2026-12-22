from datetime import datetime, timezone
from werkzeug.security import generate_password_hash, check_password_hash

from app.extensions import db


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    university = db.Column(db.String(120), nullable=True)
    level = db.Column(db.String(20), nullable=True)

    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    email_verified = db.Column(db.Boolean, default=False, nullable=False)

    created_at = db.Column(
        db.DateTime(timezone=False),
        default=_utcnow,
        nullable=False,
    )
    last_login_at = db.Column(db.DateTime(timezone=False), nullable=True)

    def set_password(self, password: str) -> None:
        """Hash the password and store it. Never store the raw password."""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        """Compare a plain-text attempt against the stored hash."""
        return check_password_hash(self.password_hash, password)

    # Flask-Login interface. is_active comes from the column above,
    # so an inactive user is rejected by Flask-Login automatically.
    @property
    def is_authenticated(self) -> bool:
        return True

    @property
    def is_anonymous(self) -> bool:
        return False

    def get_id(self) -> str:
        return str(self.id)

    def __repr__(self) -> str:
        return f"<User {self.email}>"

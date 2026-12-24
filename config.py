import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def _db_url():
    url = os.environ.get("DATABASE_URL")
    if not url:
        return f"sqlite:///{os.path.join(BASE_DIR, 'instance', 'app.db')}"
    # Render/Heroku-style URLs use postgres://, which SQLAlchemy rejects
    return url.replace("postgres://", "postgresql://", 1)


class Config:
    APP_ENV = "development"
    SQLALCHEMY_DATABASE_URI = _db_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"


class DevConfig(Config):
    APP_ENV = "development"
    DEBUG = True
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-not-secret")


class ProdConfig(Config):
    APP_ENV = "production"
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    SECRET_KEY = os.environ.get("SECRET_KEY")

    @classmethod
    def validate(cls):
        if not cls.SECRET_KEY:
            raise RuntimeError("SECRET_KEY must be set in production")


class TestConfig(Config):
    APP_ENV = "testing"
    TESTING = True
    DEBUG = False
    SECRET_KEY = "test-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False


CONFIGS = {
    "development": DevConfig,
    "production": ProdConfig,
    "testing": TestConfig,
}


def get_config():
    name = os.environ.get("APP_ENV")
    if name is None:
        raise RuntimeError(
            "APP_ENV is not set. Use 'development', 'testing', or 'production'."
        )
    try:
        return CONFIGS[name]
    except KeyError:
        raise RuntimeError(
            f"Unknown APP_ENV '{name}'. Use one of: {', '.join(CONFIGS)}."
        )

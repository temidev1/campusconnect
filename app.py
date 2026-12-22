from flask import Flask, render_template
from flask_migrate import Migrate
from config import get_config
from db import db
import os

migrate = Migrate()


def create_app():
    cfg = get_config()
    if hasattr(cfg, "validate"):
        cfg.validate()

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(cfg)
    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)

    # Import models so Alembic sees them when generating migrations
    from models import User, Opportunity, Bookmark, AuditLog  # noqa: F401

    @app.route("/")
    def home():
        return render_template("index.html")

    @app.route("/about")
    def about():
        return render_template("about.html")

    @app.route("/health")
    def health():
        return "ok"

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=app.config["DEBUG"])

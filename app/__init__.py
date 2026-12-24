import os

from flask import Flask

from app.extensions import csrf, db, login_manager, migrate


def create_app():
    from config import get_config

    cfg = get_config()
    if hasattr(cfg, "validate"):
        cfg.validate()

    base_dir = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
    instance_path = os.path.join(base_dir, "instance")

    app = Flask(
        __name__,
        instance_path=instance_path,
        instance_relative_config=True,
        template_folder="templates",
        static_folder="static",
    )
    app.config.from_object(cfg)
    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    login_manager.login_view = "auth.login"

    from app.models import AuditLog, Bookmark, Opportunity, User  # noqa: F401

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    from app.blueprints.main.routes import main as main_bp
    from app.blueprints.auth.routes import auth as auth_bp
    from app.blueprints.student.routes import student as student_bp
    from app.blueprints.admin.routes import admin as admin_bp
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(admin_bp)

    from app.cli import create_admin, bootstrap_admin
    app.cli.add_command(create_admin)
    app.cli.add_command(bootstrap_admin)

    from app.forms import LogoutForm

    @app.context_processor
    def inject_logout_form():
        return {"logout_form": LogoutForm()}

    return app

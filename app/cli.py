import click

from app.extensions import db
from app.models import User


@click.command("create-admin")
@click.option("--email", prompt="Admin email")
@click.option("--full-name", prompt="Full name")
@click.option(
    "--password",
    prompt="Password (min 15 chars)",
    hide_input=True,
    confirmation_prompt=True,
)
@click.option(
    "--force",
    is_flag=True,
    default=False,
    help="Create even if an admin already exists.",
)
def create_admin(email, full_name, password, force):
    """Create an administrator account."""
    if len(password) < 15 or len(password) > 128:
        raise click.ClickException("Password must be 15 to 128 characters.")

    if not force and User.query.filter_by(is_admin=True).first() is not None:
        raise click.ClickException(
            "An admin already exists. Re-run with --force to create another."
        )

    normalised = email.strip().lower()
    if User.query.filter_by(email=normalised).first() is not None:
        raise click.ClickException(f"Email already registered: {normalised}")

    user = User(
        email=normalised,
        full_name=full_name.strip(),
        is_admin=True,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    click.echo(f"Created admin: {normalised}")


@click.command("bootstrap-admin")
def bootstrap_admin():
    """Create the first admin from environment variables (production only)."""
    import os
    from flask import current_app

    # Guard 1: production only, and never when TESTING is true
    if current_app.config.get("APP_ENV") != "production":
        raise click.ClickException(
            "bootstrap-admin may only run with APP_ENV=production."
        )
    if current_app.config.get("TESTING"):
        raise click.ClickException(
            "bootstrap-admin refuses to run while TESTING is true."
        )

    email = (os.environ.get("ADMIN_BOOTSTRAP_EMAIL") or "").strip().lower()
    password = os.environ.get("ADMIN_BOOTSTRAP_PASSWORD") or ""
    full_name = (os.environ.get("ADMIN_BOOTSTRAP_NAME") or "Administrator").strip()

    if not email or not password:
        raise click.ClickException(
            "ADMIN_BOOTSTRAP_EMAIL and ADMIN_BOOTSTRAP_PASSWORD must be set."
        )

    # Basic email format + length check (User.email is String(120))
    if len(email) > 120 or "@" not in email or email.startswith("@") or email.endswith("@"):
        raise click.ClickException("ADMIN_BOOTSTRAP_EMAIL is not a valid email.")
    local_part, _, domain_part = email.partition("@")
    if "." not in domain_part or not local_part:
        raise click.ClickException("ADMIN_BOOTSTRAP_EMAIL is not a valid email.")

    if len(full_name) > 120:
        raise click.ClickException("ADMIN_BOOTSTRAP_NAME must be 120 characters or fewer.")

    if len(password) < 15 or len(password) > 128:
        raise click.ClickException("Password must be 15 to 128 characters.")

    if User.query.filter_by(is_admin=True).first() is not None:
        click.echo("An admin already exists. Nothing to do.")
        return

    if User.query.filter_by(email=email).first() is not None:
        raise click.ClickException(
            f"Email already registered as a non-admin: {email}"
        )

    user = User(
        email=email,
        full_name=full_name,
        is_admin=True,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    click.echo(f"Bootstrap admin created: {email}")

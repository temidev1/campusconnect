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

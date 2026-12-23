from datetime import datetime, timezone

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.forms import LoginForm, LogoutForm, RegisterForm
from app.models import User

auth = Blueprint("auth", __name__, url_prefix="/auth")


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


@auth.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.home"))
    form = RegisterForm()
    if form.validate_on_submit():
        user = User(
            email=form.email.data.strip().lower(),
            full_name=form.full_name.data.strip(),
            university=(form.university.data or "").strip() or None,
            level=form.level.data or None,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash("Account created. Please log in.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/register.html", form=form)


@auth.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.home"))
    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(form.password.data):
            if not user.is_active:
                flash("This account is inactive.", "error")
                return render_template("auth/login.html", form=form)
            login_user(user, remember=form.remember_me.data)
            user.last_login_at = _utcnow()
            db.session.commit()
            next_url = request.args.get("next")
            return redirect(next_url or url_for("main.home"))
        flash("Invalid email or password.", "error")
    return render_template("auth/login.html", form=form)


@auth.route("/logout", methods=["POST"])
@login_required
def logout():
    form = LogoutForm()
    if form.validate_on_submit():
        logout_user()
        flash("You have been logged out.", "success")
    return redirect(url_for("main.home"))

from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms import ChangePasswordForm, ProfileForm

student = Blueprint("student", __name__)


@student.route("/profile")
@login_required
def profile():
    return render_template("student/profile.html", user=current_user)


@student.route("/profile/edit", methods=["GET", "POST"])
@login_required
def edit():
    form = ProfileForm(obj=current_user)
    password_form = ChangePasswordForm()

    if form.submit_profile.data and form.validate_on_submit():
        current_user.full_name = form.full_name.data.strip()
        current_user.university = (form.university.data or "").strip() or None
        current_user.level = form.level.data or None
        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("student.profile"))

    if password_form.submit_password.data and password_form.validate_on_submit():
        if not current_user.check_password(password_form.current_password.data):
            flash("Current password is incorrect.", "error")
        else:
            current_user.set_password(password_form.new_password.data)
            db.session.commit()
            flash("Password changed.", "success")
            return redirect(url_for("student.profile"))

    return render_template(
        "student/edit.html", form=form, password_form=password_form, user=current_user
    )

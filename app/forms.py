from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, SelectField, StringField, SubmitField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Email, EqualTo, Length, Optional, ValidationError

from app.models import User


LEVEL_CHOICES = [
    SelectChoice("", "Select level (optional)"),
    SelectChoice("100", "100 Level"),
    SelectChoice("200", "200 Level"),
    SelectChoice("300", "300 Level"),
    SelectChoice("400", "400 Level"),
    SelectChoice("500", "500 Level"),
    SelectChoice("alumni", "Alumni"),
]


class RegisterForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=120)])
    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(min=15, max=128, message="Password must be 15 to 128 characters."),
        ],
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    university = StringField("University (optional)", validators=[Optional(), Length(max=120)])
    level = SelectField("Level (optional)", choices=LEVEL_CHOICES, validators=[Optional()])
    submit = SubmitField("Create account")

    def validate_email(self, field):
        normalised = (field.data or "").strip().lower()
        if User.query.filter_by(email=normalised).first():
            raise ValidationError("That email is already registered.")


class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=1, max=128)])
    remember_me = BooleanField("Remember me")
    submit = SubmitField("Log in")


class LogoutForm(FlaskForm):
    submit = SubmitField("Log out")


class ProfileForm(FlaskForm):
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=120)])
    university = StringField("University (optional)", validators=[Optional(), Length(max=120)])
    level = SelectField("Level (optional)", choices=LEVEL_CHOICES, validators=[Optional()])
    submit_profile = SubmitField("Save changes")


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("Current password", validators=[DataRequired()])
    new_password = PasswordField(
        "New password",
        validators=[
            DataRequired(),
            Length(min=15, max=128, message="Password must be 15 to 128 characters."),
        ],
    )
    confirm_new_password = PasswordField(
        "Confirm new password",
        validators=[DataRequired(), EqualTo("new_password", message="Passwords must match.")],
    )
    submit_password = SubmitField("Change password")

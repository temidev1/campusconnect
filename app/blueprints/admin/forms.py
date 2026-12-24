from flask_wtf import FlaskForm
from wtforms import BooleanField, DateField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, Optional, URL

from app.models.opportunity import CATEGORIES


CATEGORY_LABELS = {
    "scholarship": "Scholarship",
    "internship": "Internship",
    "course": "Course",
    "fellowship": "Fellowship",
    "competition": "Competition",
    "conference": "Conference",
}


CATEGORY_CHOICES = [SelectChoice(v, CATEGORY_LABELS[v]) for v in CATEGORIES]


class OpportunityForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(max=200)])
    slug = StringField("Slug (leave blank to derive from title)", validators=[Optional(), Length(max=200)])
    category = SelectField("Category", choices=CATEGORY_CHOICES, validators=[DataRequired()])
    summary = TextAreaField("Summary (160-280 chars)", validators=[DataRequired(), Length(max=500)])
    description = TextAreaField("Description", validators=[DataRequired()])
    organization = StringField("Organization", validators=[DataRequired(), Length(max=160)])
    source_url = StringField("Source URL", validators=[DataRequired(), URL(), Length(max=1000)])
    deadline = DateField("Deadline (optional)", validators=[Optional()])
    start_date = DateField("Start date (optional)", validators=[Optional()])
    location = StringField("Location (optional)", validators=[Optional(), Length(max=120)])
    is_remote = BooleanField("Remote / online")
    eligibility = TextAreaField("Eligibility (optional)", validators=[Optional()])
    how_to_apply = TextAreaField("How to apply (optional)", validators=[Optional()])
    submit = SubmitField("Save")


class RejectForm(FlaskForm):
    reason = TextAreaField("Reason for rejection", validators=[DataRequired(), Length(min=3, max=1000)])
    submit = SubmitField("Reject")

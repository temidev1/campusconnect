from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.blueprints.admin.decorators import admin_required
from app.blueprints.admin.forms import OpportunityForm, RejectForm
from app.extensions import db
from app.models import AuditLog, Opportunity, User
from app.services import admin_service, audit_service, opportunity_service

admin = Blueprint("admin", __name__, url_prefix="/admin")

PER_PAGE = 20


@admin.route("/")
@admin_required
def index():
    counts = admin_service.dashboard_counts()
    return render_template("admin/index.html", counts=counts)


@admin.route("/opportunities")
@admin_required
def opportunities():
    status = request.args.get("status", "all")
    page = request.args.get("page", 1, type=int) or 1
    query = Opportunity.query
    if status in ("pending", "approved", "rejected", "expired", "archived"):
        query = query.filter_by(status=status)
    query = query.order_by(Opportunity.created_at.desc(), Opportunity.id.desc())
    total = query.count()
    rows = query.limit(PER_PAGE).offset((page - 1) * PER_PAGE).all()
    pages = (total + PER_PAGE - 1) // PER_PAGE if total else 0
    return render_template(
        "admin/opportunities_list.html",
        rows=rows, status=status, page=page, pages=pages, total=total,
    )


@admin.route("/opportunities/new", methods=["GET", "POST"])
@admin_required
def opportunity_new():
    form = OpportunityForm()
    if form.validate_on_submit():
        data = {
            "title": form.title.data,
            "slug": form.slug.data or "",
            "category": form.category.data,
            "summary": form.summary.data,
            "description": form.description.data,
            "organization": form.organization.data,
            "source_url": form.source_url.data,
            "deadline": form.deadline.data,
            "start_date": form.start_date.data,
            "location": form.location.data,
            "is_remote": form.is_remote.data,
            "eligibility": form.eligibility.data,
            "how_to_apply": form.how_to_apply.data,
        }
        result = opportunity_service.create(data, current_user)
        if result["ok"]:
            flash("Opportunity created (pending review).", "success")
            return redirect(url_for("admin.opportunity_detail", opp_id=result["opportunity"].id))
        flash(result["error"], "error")
    return render_template("admin/opportunity_form.html", form=form, mode="new", opportunity=None)


@admin.route("/opportunities/<int:opp_id>")
@admin_required
def opportunity_detail(opp_id):
    opp = db.session.get(Opportunity, opp_id)
    if opp is None:
        abort(404)
    reject_form = RejectForm()
    return render_template("admin/opportunity_detail.html", opp=opp, reject_form=reject_form)


@admin.route("/opportunities/<int:opp_id>/approve", methods=["POST"])
@admin_required
def opportunity_approve(opp_id):
    result = opportunity_service.approve(opp_id, current_user)
    if result["ok"]:
        flash("Opportunity approved.", "success")
    else:
        flash(result["error"], "error")
    return redirect(url_for("admin.opportunity_detail", opp_id=opp_id))


@admin.route("/opportunities/<int:opp_id>/reject", methods=["GET", "POST"])
@admin_required
def opportunity_reject(opp_id):
    opp = db.session.get(Opportunity, opp_id)
    if opp is None:
        abort(404)
    form = RejectForm()
    if form.validate_on_submit():
        result = opportunity_service.reject(opp_id, form.reason.data, current_user)
        if result["ok"]:
            flash("Opportunity rejected.", "success")
            return redirect(url_for("admin.opportunity_detail", opp_id=opp_id))
        flash(result["error"], "error")
    return render_template("admin/reject_form.html", opp=opp, form=form)


@admin.route("/opportunities/<int:opp_id>/edit", methods=["GET", "POST"])
@admin_required
def opportunity_edit(opp_id):
    opp = db.session.get(Opportunity, opp_id)
    if opp is None:
        abort(404)
    form = OpportunityForm(obj=opp)
    if form.validate_on_submit():
        data = {
            "title": form.title.data,
            "slug": form.slug.data or "",
            "category": form.category.data,
            "summary": form.summary.data,
            "description": form.description.data,
            "organization": form.organization.data,
            "source_url": form.source_url.data,
            "deadline": form.deadline.data,
            "start_date": form.start_date.data,
            "location": form.location.data,
            "is_remote": form.is_remote.data,
            "eligibility": form.eligibility.data,
            "how_to_apply": form.how_to_apply.data,
        }
        result = opportunity_service.update(opp_id, data, current_user)
        if result["ok"]:
            if result["reopened"]:
                flash("Opportunity updated and reopened for review.", "success")
            else:
                flash("Opportunity updated.", "success")
            return redirect(url_for("admin.opportunity_detail", opp_id=opp_id))
        flash(result["error"], "error")
    return render_template("admin/opportunity_form.html", form=form, mode="edit", opportunity=opp)


@admin.route("/opportunities/<int:opp_id>/expire", methods=["POST"])
@admin_required
def opportunity_expire(opp_id):
    result = opportunity_service.mark_expired(opp_id, current_user)
    if result["ok"]:
        flash("Opportunity marked expired.", "success")
    else:
        flash(result["error"], "error")
    return redirect(url_for("admin.opportunity_detail", opp_id=opp_id))


@admin.route("/audit")
@admin_required
def audit():
    entries = audit_service.list_recent(limit=200)
    actors = {u.id: u for u in User.query.filter(User.id.in_([e.actor_id for e in entries])).all()} if entries else {}
    return render_template("admin/audit_log.html", entries=entries, actors=actors)


@admin.route("/users")
@admin_required
def users():
    page = request.args.get("page", 1, type=int) or 1
    result = admin_service.list_users(page=page, per_page=50)
    return render_template("admin/users_list.html", result=result)

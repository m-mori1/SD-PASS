from flask import render_template, request
from sqlalchemy import case
from sqlalchemy.orm import joinedload

from extensions import db
from models import Application, Project
from utils.auth import login_required, roles_required
from . import bp

FINAL_STATUSES = {"承認済み", "完了"}


@bp.route("/")
@login_required
@roles_required("admin")
def completed_list():
    fiscal_year = (request.args.get("fiscal_year") or "").strip()

    request_date_order = case(
        (Application.request_date.is_(None), 1),
        else_=0,
    )

    query = (
        Application.query.options(joinedload(Application.project))
        .filter(Application.status.in_(FINAL_STATUSES))
        .order_by(
            request_date_order,
            Application.request_date.desc(),
            Application.id.desc(),
        )
    )

    if fiscal_year:
        query = query.join(Application.project).filter(Project.fiscal_year == fiscal_year)

    applications = query.all()
    fiscal_years = [
        fy
        for fy, in db.session.query(Project.fiscal_year)
        .distinct()
        .order_by(Project.fiscal_year.asc())
    ]

    return render_template(
        "audit_log.html",
        applications=applications,
        fiscal_years=fiscal_years,
        selected_fiscal_year=fiscal_year,
    )

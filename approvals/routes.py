from flask import abort, jsonify, render_template, request
from sqlalchemy import case
from sqlalchemy.orm import joinedload

from extensions import db
from models import Application, Department, Project
from utils.auth import login_required
from . import bp


@bp.route("/pending")
@login_required
def pending():
    approver = (request.args.get("approver") or "").strip()

    request_date_order = case(
        (Application.request_date.is_(None), 1),
        else_=0,
    )

    query = (
        Application.query.options(joinedload(Application.project))
        .filter(Application.status == "承認待ち")
        .order_by(
            request_date_order,
            Application.request_date.desc(),
            Application.id.desc(),
        )
    )

    if approver:
        like = f"%{approver}%"
        query = query.filter(Application.next_approver.ilike(like))

    applications = query.all()
    return render_template("approvals.html", applications=applications, approver=approver)


@bp.route("/routes")
@login_required
def route_preview():
    return render_template("approval_routes.html")


def _advance_approver(application: Application) -> None:
    project: Project | None = application.project
    departments = project.departments if project else []

    if not departments:
        application.next_approver = None
        application.status = "承認済み"
        application.current_dept_idx = None
        application.current_level = None
        return

    idx = (application.current_dept_idx or 0) + 1
    if idx >= len(departments):
        application.next_approver = None
        application.status = "承認済み"
        application.current_dept_idx = None
        application.current_level = None
        return

    application.current_dept_idx = idx
    next_dept: Department = departments[idx]
    application.next_approver = next_dept.gm or next_dept.dm
    if not application.next_approver:
        _advance_approver(application)


def _revert_approver(application: Application) -> None:
    idx = (application.current_dept_idx or 0) - 1
    if idx < 0 or not application.project:
        application.next_approver = None
        application.current_dept_idx = None
        application.current_level = None
        application.status = "差戻し"
        return

    departments = application.project.departments or []
    if idx >= len(departments):
        idx = len(departments) - 1

    application.current_dept_idx = idx
    prev_dept = departments[idx]
    application.next_approver = prev_dept.gm or prev_dept.dm
    application.status = "差戻し"


@bp.post("/api/applications/<string:request_id>/approve")
@login_required
def api_approve(request_id: str):
    application = (
        Application.query.options(joinedload(Application.project).joinedload(Project.departments))
        .filter(Application.request_id == request_id)
        .first_or_404()
    )

    if application.status not in {"承認待ち", "差戻し"}:
        abort(409, description="現在のステータスでは承認できません。")

    _advance_approver(application)
    db.session.commit()
    return jsonify(application.to_dict())


@bp.post("/api/applications/<string:request_id>/reject")
@login_required
def api_reject(request_id: str):
    application = Application.query.filter(Application.request_id == request_id).first_or_404()
    if application.status not in {"承認待ち", "差戻し"}:
        abort(409, description="現在のステータスでは却下できません。")

    application.status = "却下"
    application.next_approver = None
    application.current_dept_idx = None
    application.current_level = None
    db.session.commit()
    return jsonify(application.to_dict())


@bp.post("/api/applications/<string:request_id>/remand")
@login_required
def api_remand(request_id: str):
    application = (
        Application.query.options(joinedload(Application.project).joinedload(Project.departments))
        .filter(Application.request_id == request_id)
        .first_or_404()
    )

    if application.status not in {"承認待ち", "承認済み"}:
        abort(409, description="現在のステータスでは差戻しできません。")

    _revert_approver(application)
    db.session.commit()
    return jsonify(application.to_dict())

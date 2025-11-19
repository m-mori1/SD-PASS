from flask import abort, current_app, jsonify, render_template, request
from sqlalchemy import case, or_
from sqlalchemy.orm import joinedload

from extensions import db
from models import Application, Project
from utils.auth import login_required, roles_required
from utils.workflow import build_workflow_entries
from . import bp

PENDING = "承認待ち"
APPROVED = "承認済み"
COMPLETED = "完了"
REMANDED = "差戻し"
REJECTED = "却下"


@bp.route("/pending")
@login_required
@roles_required("approver", "admin")
def pending():
    keyword = (request.args.get("keyword") or "").strip()

    request_date_order = case(
        (Application.request_date.is_(None), 1),
        else_=0,
    )

    query = (
        Application.query.options(joinedload(Application.project))
        .filter(Application.status == PENDING)
        .order_by(
            request_date_order,
            Application.request_date.desc(),
            Application.id.desc(),
        )
    )

    if keyword:
        like = f"%{keyword}%"
        query = query.join(Project).filter(
            or_(
                Application.request_id.ilike(like),
                Application.doc_name.ilike(like),
                Application.applicant.ilike(like),
                Application.app_type.ilike(like),
                Application.next_approver.ilike(like),
                Project.code.ilike(like),
                Project.name.ilike(like),
            )
        )

    applications = query.all()
    pending_count = len(applications)
    return render_template(
        "approvals.html",
        applications=applications,
        keyword=keyword,
        pending_count=pending_count,
    )


def _workflow_entries(application: Application):
    system_codes = current_app.config.get("SYSTEM_APPROVAL_DEPARTMENT_CODES")
    return build_workflow_entries(application.project, application.app_type, system_codes)


def _advance_approver(application: Application) -> None:
    entries = _workflow_entries(application)
    if not entries:
        application.next_approver = None
        application.status = COMPLETED
        application.current_level = None
        application.current_dept_idx = None
        return

    idx = (application.current_level or 0) + 1
    if idx >= len(entries):
        application.next_approver = None
        application.status = APPROVED
        application.current_level = len(entries)
    else:
        application.next_approver = entries[idx].name
        application.status = PENDING
        application.current_level = idx
    application.current_dept_idx = None


def _revert_approver(application: Application) -> None:
    entries = _workflow_entries(application)
    if not entries:
        application.next_approver = None
        application.current_level = None
        application.current_dept_idx = None
        application.status = PENDING
        return

    idx = max(0, (application.current_level or 0) - 1)
    application.current_level = idx
    application.next_approver = entries[idx].name
    application.current_dept_idx = None
    application.status = REMANDED


@bp.post("/api/applications/<string:request_id>/approve")
@login_required
@roles_required("approver", "admin")
def api_approve(request_id: str):
    application = (
        Application.query.options(joinedload(Application.project).joinedload(Project.departments))
        .filter(Application.request_id == request_id)
        .first_or_404()
    )

    if application.status not in {PENDING, REMANDED}:
        abort(409, description="現在のステータスでは承認できません。")

    _advance_approver(application)
    db.session.commit()
    return jsonify(application.to_dict())


@bp.post("/api/applications/<string:request_id>/reject")
@login_required
@roles_required("approver", "admin")
def api_reject(request_id: str):
    application = Application.query.filter(Application.request_id == request_id).first_or_404()
    if application.status not in {PENDING, REMANDED}:
        abort(409, description="現在のステータスでは却下できません。")

    application.status = REJECTED
    application.next_approver = None
    application.current_dept_idx = None
    application.current_level = None
    db.session.commit()
    return jsonify(application.to_dict())


@bp.post("/api/applications/<string:request_id>/remand")
@login_required
@roles_required("approver", "admin")
def api_remand(request_id: str):
    application = (
        Application.query.options(joinedload(Application.project).joinedload(Project.departments))
        .filter(Application.request_id == request_id)
        .first_or_404()
    )

    if application.status not in {PENDING, APPROVED}:
        abort(409, description="現在のステータスでは差戻しできません。")

    _revert_approver(application)
    db.session.commit()
    return jsonify(application.to_dict())

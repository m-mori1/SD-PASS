from flask import abort, current_app, jsonify, render_template, request, session
from sqlalchemy import case, or_
from sqlalchemy.orm import joinedload

from extensions import db
from models import Application, ApplicationAudit, Project, Department
from utils.auth import login_required, roles_required
from utils.workflow import build_workflow_entries, WorkflowEntry
from . import bp

# ステータス
PENDING = "承認待ち"
APPROVED = "承認済み"
COMPLETED = "完了"
REMANDED = "差戻し"
REJECTED = "却下"

ROLE_LABEL = {
    "system_gm": "GM",
    "system_dm": "DM",
    "initiative_gm": "GM",
    "initiative_dm": "DM",
    "department_gm": "GM",
    "department_dm": "DM",
    "system_owner": "-",
}


@bp.route("/pending")
@login_required
@roles_required("approver", "admin")
def pending():
    keyword = (request.args.get("keyword") or "").strip()

    request_date_order = case((Application.request_date.is_(None), 1), else_=0)
    user = session.get("user") or {}

    query = (
        Application.query.options(joinedload(Application.project))
        .filter(Application.status == PENDING)
        .order_by(
            request_date_order,
            Application.request_date.desc(),
            Application.id.desc(),
        )
    )

    if not user.get("is_admin"):
        approver_filters = []
        candidate = (user.get("name") or "").strip()
        if candidate:
            approver_filters.append(Application.next_approver == candidate)
        email_candidate = (user.get("email") or "").strip()
        if email_candidate:
            approver_filters.append(Application.next_approver == email_candidate)
        if approver_filters:
            query = query.filter(or_(*approver_filters))
        else:
            query = query.filter(False)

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


def _get_system_department_label(project: Project) -> str:
    codes = current_app.config.get("SYSTEM_APPROVAL_DEPARTMENT_CODES") or []
    if isinstance(codes, str):
        codes = [code.strip() for code in codes.split(",") if code.strip()]
    if not codes:
        return "-"
    dept = Department.query.filter(Department.code.in_(codes)).order_by(Department.code.asc()).first()
    if dept:
        return dept.name or dept.code or "-"
    return codes[0]


def _workflow_entries(application: Application):
    applicant = (application.applicant or "").strip()
    dept_label = "-"
    if application.project and application.project.departments:
        first_dept = application.project.departments[0]
        dept_label = (first_dept.name or first_dept.code or "-")
    else:
        dept_label = _get_system_department_label(application.project)

    owner_name = ""
    if application.project and application.project.system_owner and application.project.system_owner.name:
        owner_name = (application.project.system_owner.name or "").strip()
    elif application.project and application.project.owner:
        owner_name = (application.project.owner or "").strip()

    # 要件定義は申請者とシステム担当者が異なる場合のみシステム担当者承認を挟む
    if application.app_type == "要件定義":
        if owner_name and applicant and owner_name != applicant:
            return [
                WorkflowEntry(
                    role="system_owner",
                    name=owner_name,
                    department_name=dept_label,
                )
            ]
        return []

    system_codes = current_app.config.get("SYSTEM_APPROVAL_DEPARTMENT_CODES")
    entries = build_workflow_entries(application.project, application.app_type, system_codes)

    if owner_name and applicant and owner_name != applicant:
        entries = [
            WorkflowEntry(
                role="system_owner",
                name=owner_name,
                department_name=dept_label,
            )
        ] + entries
    return entries


def _skip_auto_entries(entries, start_index: int) -> int:
    idx = start_index
    while idx < len(entries) and getattr(entries[idx], "auto_skip", False):
        idx += 1
    return idx


def _advance_approver(application: Application) -> None:
    entries = _workflow_entries(application)
    if not entries:
        application.next_approver = None
        application.status = COMPLETED
        application.current_level = None
        application.current_dept_idx = None
        return

    current_idx = application.current_level or 0

    # 自動スキップ分を履歴に残す
    skip_idx = current_idx + 1
    while skip_idx < len(entries) and entries[skip_idx].auto_skip:
        raw_role = entries[skip_idx].role
        role_label = ROLE_LABEL.get(raw_role, "-") if raw_role in ROLE_LABEL else "-"
        dept_label = (
            entries[skip_idx].department_name
            or entries[skip_idx].department_code
            or _get_system_department_label(application.project)
        )
        _record_audit(
            application,
            "承認",
            actor=entries[skip_idx].name,
            dept_label=dept_label,
            role_label=role_label,
            remark="スキップ",
        )
        skip_idx += 1

    idx = _skip_auto_entries(entries, current_idx + 1)
    if idx >= len(entries):
        application.next_approver = None
        application.status = COMPLETED
        application.current_level = len(entries)
    else:
        application.next_approver = entries[idx].name
        application.status = PENDING
        application.current_level = idx
    application.current_dept_idx = None


def _revert_approver(application: Application) -> None:
    application.status = REMANDED
    application.next_approver = None
    application.current_level = None
    application.current_dept_idx = None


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

    current_index = application.current_level or 0
    entries = _workflow_entries(application)
    if entries and current_index < len(entries):
        entry = entries[current_index]
        role_key = entry.role
        role_label = ROLE_LABEL.get(role_key, "-") if role_key in ROLE_LABEL else "-"
        dept_label = entry.department_name or entry.department_code or _get_system_department_label(application.project)
        _record_audit(
            application,
            "承認",
            dept_label=dept_label,
            role_label=role_label,
            remark="",
        )
    else:
        _record_audit(application, "承認")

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
    _record_audit(application, "却下", dept_label="-", role_label="-", remark="")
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

    _record_audit(application, "差戻し")
    _revert_approver(application)
    db.session.commit()
    return jsonify(application.to_dict())


def _record_audit(
    application: Application,
    action: str,
    note: str | None = None,
    *,
    actor: str | None = None,
    dept_label: str | None = None,
    role_label: str | None = None,
    remark: str | None = None,
) -> None:
    user = session.get("user") or {}
    actor = actor or user.get("name") or user.get("email")
    if dept_label is not None or role_label is not None or remark is not None:
        composed_note = f"{dept_label or '-'}|||{role_label or ''}|||{remark or ''}"
    else:
        composed_note = note
    event = ApplicationAudit(application=application, action=action, actor=actor, note=composed_note)
    db.session.add(event)

from flask import abort, current_app, jsonify, render_template, request, session
from sqlalchemy import case, false, or_
from sqlalchemy.orm import joinedload

from extensions import db
from models import Application, ApplicationAudit, Project, Department
from utils.auth import login_required, roles_required
from utils.notifications import (
    notify_applicant_reject,
    notify_applicant_remand,
    notify_next_approver,
)
from utils.workflow import build_workflow_entries, WorkflowEntry
from . import bp

# 繧ｹ繝・・繧ｿ繧ｹ
PENDING = "承認待ち"
APPROVED = "承認済み"
COMPLETED = "完了"
REMANDED = "差戻し"
REJECTED = "却下"
SUBMITTED = "申請中"

ROLE_LABEL = {
    "system_gm": "GM",
    "system_dm": "DM",
    "initiative_gm": "GM",
    "initiative_dm": "GM",
    "department_gm": "GM",
    "department_dm": "DM",
    "system_owner": "-",
}

UNAPPROVED_STATUSES = frozenset({SUBMITTED, PENDING, REMANDED})
APPROVED_STATUSES = frozenset({APPROVED, COMPLETED})
STATE_FILTER_STATUSES = {
    "unapproved": UNAPPROVED_STATUSES,
    "approved": APPROVED_STATUSES,
    "all": UNAPPROVED_STATUSES | APPROVED_STATUSES,
}
STATE_OPTIONS = [
    ("unapproved", "未承認"),
    ("approved", "承認済"),
    ("all", "すべて"),
]
DEFAULT_STATE_FILTER = "unapproved"


def _resolve_session_role_label(application: Application) -> str | None:
    user = session.get("user") or {}
    candidates = {
        (user.get("name") or "").strip(),
        (user.get("email") or "").strip(),
    }
    candidates = {value for value in candidates if value}
    if not candidates:
        return None
    entries = _workflow_entries(application)
    for entry in entries:
        entry_name = (entry.name or "").strip()
        if entry_name and entry_name in candidates:
            return ROLE_LABEL.get(entry.role, "-") if entry.role else "-"
    if user.get("is_admin"):
        return "GM"
    if user.get("is_approver"):
        return "DM"
    return None

@bp.route("/pending")
@login_required
@roles_required("approver", "admin", "system_owner")
def pending():
    state = (request.args.get("state") or DEFAULT_STATE_FILTER).strip().lower()
    if state not in STATE_FILTER_STATUSES:
        state = DEFAULT_STATE_FILTER
    allowed_statuses = STATE_FILTER_STATUSES[state]

    request_date_order = case((Application.request_date.is_(None), 1), else_=0)
    order_by_clause = (
        request_date_order,
        Application.request_date.desc(),
        Application.id.desc(),
    )
    user = session.get("user") or {}
    name_value = (user.get("name") or "").strip()
    candidates = [name_value] if name_value else []

    if not candidates:
        candidate_filter = false()
    else:
        pending_expr = Application.next_approver.in_(candidates)
        candidate_filter = pending_expr

    base_query = (
        Application.query.options(joinedload(Application.project))
        .filter(candidate_filter)
    )
    query = base_query.filter(Application.status.in_(allowed_statuses)).order_by(*order_by_clause)
    applications = query.all()
    for app in applications:
        current_status = (app.status or "")
        app.approval_state = "承認済" if current_status in APPROVED_STATUSES else "未承認"

    unapproved_count = base_query.filter(Application.status.in_(UNAPPROVED_STATUSES)).count()
    approved_count = base_query.filter(Application.status.in_(APPROVED_STATUSES)).count()

    return render_template(
        "approvals.html",
        applications=applications,
        selected_state=state,
        state_options=STATE_OPTIONS,
        unapproved_count=unapproved_count,
        approved_count=approved_count,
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


def _first_project_department_label(project: Project) -> str:
    sys_codes = current_app.config.get("SYSTEM_APPROVAL_DEPARTMENT_CODES")
    if sys_codes:
        return "システム"
    dept: Department | None = (project.departments or [None])[0]
    if not dept:
        return "-"
    return dept.name or dept.code or "-"


def _workflow_entries(application: Application):
    applicant = (application.applicant or "").strip()
    # 驛ｨ髢繝ｩ繝吶Ν縺ｯ繧ｷ繧ｹ繝・Β驛ｨ髢繧貞━蜈医＠縲∝ｿ・ｦ√↓蠢懊§縺ｦ繝励Ο繧ｸ繧ｧ繧ｯ繝医・蜈磯ｭ驛ｨ髢繧定｡ｨ遉ｺ
    system_dept_label = _get_system_department_label(application.project)
    dept_label = system_dept_label
    if application.project and application.project.departments:
        first_dept = application.project.departments[0]
        dept_label = (first_dept.name or first_dept.code or system_dept_label or "-")

    owner_name = ""
    if application.project and application.project.system_owner and application.project.system_owner.name:
        owner_name = (application.project.system_owner.name or "").strip()
    elif application.project and application.project.owner:
        owner_name = (application.project.owner or "").strip()

    # 隕∽ｻｶ螳夂ｾｩ縺ｯ逕ｳ隲玖・→繧ｷ繧ｹ繝・Β諡・ｽ楢・′逡ｰ縺ｪ繧句ｴ蜷医・縺ｿ繧ｷ繧ｹ繝・Β諡・ｽ楢・価隱阪ｒ謖溘・
    if application.app_type == "隕∽ｻｶ螳夂ｾｩ":
        if owner_name and applicant and owner_name != applicant:
            return [
                WorkflowEntry(
                    role="system_owner",
                    name=owner_name,
                    department_name=system_dept_label,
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
                department_name=system_dept_label,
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

    # 譌｢蟄倥・GM險倬鹸譛臥┌繧堤｢ｺ隱阪☆繧玖｣懷勧
    def _has_gm_history(dept_label: str, actor: str) -> bool:
        for ev in application.audit_events or []:
            raw_note = ev.note or ""
            d_label = None
            r_label = None
            if "|||" in raw_note:
                parts = raw_note.split("|||")
                d_label = parts[0] if parts else None
                r_label = parts[1] if len(parts) > 1 else None
            if d_label == dept_label and (r_label or "") == "GM" and (ev.actor or "") == (actor or ""):
                return True
        return False

    # 閾ｪ蜍輔せ繧ｭ繝・・蛻・ｒ螻･豁ｴ縺ｫ谿九☆
    skip_idx = current_idx + 1
    while skip_idx < len(entries) and entries[skip_idx].auto_skip:
        raw_role = entries[skip_idx].role
        role_label = ROLE_LABEL.get(raw_role, "-") if raw_role in ROLE_LABEL else "-"
        dept_label = (
            entries[skip_idx].department_name
            or entries[skip_idx].department_code
            or _get_system_department_label(application.project)
        )
        # GM=DM 蜷御ｸ莠ｺ迚ｩ縺ｧ DM 縺瑚・蜍輔せ繧ｭ繝・・縺輔ｌ繧句ｴ蜷医∵里縺ｫGM陦後′縺ｪ縺代ｌ縺ｰGM繧ｹ繧ｭ繝・・繧定ｿｽ蜉縺吶ｋ
        if raw_role.endswith("_dm") and not _has_gm_history(dept_label, entries[skip_idx].name or ""):
            _record_audit(
                application,
                "謇ｿ隱・繧ｹ繧ｭ繝・・)",
                actor=entries[skip_idx].name,
                dept_label=dept_label,
                role_label="GM",
                remark="",
            )
        _record_audit(
            application,
            "承認(スキップ)" if entries[skip_idx].auto_skip else "承認",
            actor=entries[skip_idx].name,
            dept_label=dept_label,
            role_label=role_label,
            remark="",
        )
        skip_idx += 1

    idx = _skip_auto_entries(entries, current_idx + 1)
    if idx >= len(entries):
        application.next_approver = None
        application.status = COMPLETED
        application.current_level = len(entries)
    else:
        next_name = entries[idx].name
        application.next_approver = next_name
        application.status = PENDING
        application.current_level = idx
        notify_next_approver(application, next_name)
    application.current_dept_idx = None


def _revert_approver(application: Application) -> None:
    application.status = REMANDED
    application.next_approver = None
    application.current_level = None
    application.current_dept_idx = None


@bp.post("/api/applications/<string:request_id>/approve")
@login_required
@roles_required("approver", "admin", "system_owner")
def api_approve(request_id: str):
    data = request.get_json(silent=True) or {}
    comment = (data.get("comment") or "").strip()
    application = (
        Application.query.options(joinedload(Application.project).joinedload(Project.departments))
        .filter(
            Application.request_id == request_id,
            Application.status.in_({PENDING, REMANDED}),
        )
        .first_or_404()
    )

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
            remark=comment,
        )
    else:
        _record_audit(application, "承認", remark=comment)

    _advance_approver(application)
    db.session.commit()
    return jsonify(application.to_dict())


@bp.post("/api/applications/<string:request_id>/reject")
@login_required
@roles_required("approver", "admin", "system_owner")
def api_reject(request_id: str):
    application = (
        Application.query.filter(
            Application.request_id == request_id,
            Application.status.in_({PENDING, REMANDED}),
        ).first_or_404()
    )

    data = request.get_json(silent=True) or {}
    comment = (data.get("comment") or "").strip()
    if not comment:
        return jsonify({"message": "コメントを入力してください。"}), 400

    application.status = REJECTED
    application.next_approver = None
    application.current_dept_idx = None
    application.current_level = None
    _record_audit(application, "却下", dept_label="-", role_label="-", remark=comment)
    db.session.commit()
    try:
        notify_applicant_reject(application, comment)
    except Exception:
        current_app.logger.exception("[mail] applicant reject notification failed for %s", request_id)
    return jsonify(application.to_dict())


@bp.post("/api/applications/<string:request_id>/remand")
@login_required
@roles_required("approver", "admin", "system_owner")
def api_remand(request_id: str):
    application = (
        Application.query.options(joinedload(Application.project).joinedload(Project.departments))
        .filter(
            Application.request_id == request_id,
            Application.status.in_({PENDING, APPROVED}),
        )
        .first_or_404()
    )

    dept_label = _first_project_department_label(application.project)
    role_label = "-"
    entries = _workflow_entries(application)
    current_idx = application.current_level or 0
    if entries and 0 <= current_idx < len(entries):
        entry = entries[current_idx]
        dept_label = (
            entry.department_name
            or entry.department_code
            or dept_label
        )
        role_label = ROLE_LABEL.get(entry.role, "-") if entry.role in ROLE_LABEL else "-"

    comment = ((request.get_json(silent=True) or {}).get("comment") or "").strip()
    if not comment:
        return jsonify({"message": "コメントを入力してください。"}), 400
    _record_audit(application, "差戻し", dept_label=dept_label, role_label=role_label, remark=comment)
    _revert_approver(application)
    db.session.commit()
    try:
        notify_applicant_remand(application, comment)
    except Exception:
        current_app.logger.exception("[mail] applicant remand notification failed for %s", request_id)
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
    if role_label is None and application:
        resolved = _resolve_session_role_label(application)
        if resolved:
            role_label = resolved
    if dept_label is not None or role_label is not None or remark is not None:
        composed_note = f"{dept_label or '-'}|||{role_label or ''}|||{remark or ''}"
    else:
        composed_note = note
    event = ApplicationAudit(application=application, action=action, actor=actor, note=composed_note)
    db.session.add(event)

from __future__ import annotations

from datetime import datetime
from typing import List, Set

from flask import abort, jsonify, render_template, request, session
from sqlalchemy import case, or_
from sqlalchemy.orm import joinedload

from extensions import db
from models import Application, Project
from utils.auth import login_required
from . import bp


APPLICANT_ONLY_TYPES: Set[str] = {"申請不要"}
APP_TYPES_BY_DEVTYPE: dict[str, List[str]] = {
    "開発": ["要件定義", "基本設計", "開発・結合テスト", "受入テスト", "リリース"],
    "保守": ["計画・承認", "実施・報告"],
    "内製": ["計画・承認", "実施・報告"],
}


def _nulls_last(column):
    """Return a SQL expression that emulates NULLS LAST on SQL Server."""
    return case((column.is_(None), 1), else_=0)


def _get_sequence(project: Project) -> List[str]:
    return APP_TYPES_BY_DEVTYPE.get(project.dev_type, [])


def _existing_app_types(project: Project) -> Set[str]:
    rows = (
        Application.query.with_entities(Application.app_type)
        .filter(Application.project_id == project.id)
        .all()
    )
    return {row[0] for row in rows if row[0]}


def _next_app_types(project: Project) -> List[str]:
    sequence = _get_sequence(project)
    if not sequence:
        return []

    existing = _existing_app_types(project)
    for app_type in sequence:
        if app_type not in existing:
            return [app_type]
    return []


@bp.route("/")
@login_required
def list_applications():
    status = (request.args.get("status") or "").strip()
    keyword = (request.args.get("keyword") or "").strip()

    query = Application.query.options(joinedload(Application.project))

    if status:
        query = query.filter(Application.status == status)

    if keyword:
        like = f"%{keyword}%"
        query = (
            query.join(Project)
            .filter(
                or_(
                    Application.request_id.ilike(like),
                    Application.doc_name.ilike(like),
                    Application.applicant.ilike(like),
                    Application.next_approver.ilike(like),
                    Project.code.ilike(like),
                    Project.name.ilike(like),
                )
            )
        )

    applications = (
        query.order_by(
            _nulls_last(Application.request_date),
            Application.request_date.desc(),
            Application.id.desc(),
        ).all()
    )

    status_rows = (
        db.session.query(Application.status)
        .distinct()
        .order_by(Application.status.asc())
        .all()
    )
    statuses = [row[0] for row in status_rows if row[0]] or [
        "承認待ち",
        "承認済み",
        "承認不要",
        "差戻し",
        "却下",
    ]

    return render_template(
        "applications.html",
        applications=applications,
        statuses=statuses,
        selected_status=status,
        keyword=keyword,
    )


@bp.route("/new")
@login_required
def new_application():
    user = session.get("user") or {}
    return render_template("new_application.html", user=user)


@bp.route("/detail")
@login_required
def application_detail():
    request_id = (request.args.get("id") or "").strip()
    if not request_id:
        abort(404)

    application = (
        Application.query.options(
            joinedload(Application.project).joinedload(Project.departments),
            joinedload(Application.project).joinedload(Project.system_owner),
            joinedload(Application.audit_events),
        )
        .filter(Application.request_id == request_id)
        .first()
    )

    if not application:
        abort(404)

    application.audit_events.sort(key=lambda event: event.timestamp)

    return render_template("application_detail.html", application=application)


@bp.get("/api/applications/<string:request_id>")
@login_required
def api_get_application(request_id: str):
    application = (
        Application.query.options(
            joinedload(Application.project).joinedload(Project.departments),
            joinedload(Application.project).joinedload(Project.system_owner),
            joinedload(Application.audit_events),
        )
        .filter(Application.request_id == request_id)
        .first_or_404()
    )
    payload = application.to_dict(with_audit=True)
    if application.project:
        payload["project"] = application.project.to_dict(with_departments=True)
    return jsonify(payload)


@bp.get("/api/applications/next-types/<string:project_code>")
@login_required
def api_next_app_types(project_code: str):
    project = (
        Project.query.options(joinedload(Project.departments))
        .filter(Project.code == project_code)
        .first_or_404()
    )
    sequence = _get_sequence(project)
    allowed = _next_app_types(project)
    return jsonify(
        {
            "projectCode": project.code,
            "devType": project.dev_type,
            "allowedTypes": allowed,
            "sequence": sequence,
        }
    )


def _generate_request_id() -> str:
    prefix = datetime.utcnow().strftime("AP-%Y%m%d")
    like_pattern = f"{prefix}-%"
    last = (
        Application.query.with_entities(Application.request_id)
        .filter(Application.request_id.like(like_pattern))
        .order_by(Application.request_id.desc())
        .first()
    )
    if last:
        try:
            sequence = int(last[0].split("-")[-1]) + 1
        except (ValueError, IndexError):
            sequence = 1
    else:
        sequence = 1
    return f"{prefix}-{sequence:03d}"


def _compute_next_approver(project: Project, app_type: str):
    if app_type in APPLICANT_ONLY_TYPES:
        return None, -1, 0

    departments = project.departments or []
    if not departments:
        return None, 0, 1

    first_department = departments[0]
    approver = first_department.gm or first_department.dm
    return approver, 0, 1


def _validate_app_type(project: Project, app_type: str) -> None:
    sequence = _get_sequence(project)
    if sequence and app_type not in sequence and app_type not in APPLICANT_ONLY_TYPES:
        raise ValueError(
            f"申請種別「{app_type}」はプロジェクト（開発区分: {project.dev_type}）では選択できません。"
        )

    allowed_next = _next_app_types(project)
    if allowed_next and app_type not in allowed_next:
        allowed_label = "、".join(allowed_next)
        raise ValueError(
            f"次に申請できる種別は「{allowed_label}」のみです。申請の順番を確認してください。"
        )
    if not allowed_next and sequence:
        raise ValueError("すべてのステップを申請済みのため、追加の申請はできません。")


@bp.post("/api/applications")
@login_required
def api_create_application():
    data = request.get_json(silent=True) or {}

    project_code = (data.get("projectCode") or "").strip()
    app_type = (data.get("appType") or "").strip()
    applicant = (data.get("applicant") or "").strip()
    request_date_raw = (data.get("requestDate") or "").strip()
    description = (data.get("description") or "").strip()
    attachments_raw = (data.get("attachment") or "").strip()
    custom_request_id = (data.get("requestId") or "").strip()

    if not project_code:
        return jsonify({"message": "プロジェクトを選択してください。"}), 400
    if not app_type:
        return jsonify({"message": "申請種別を選択してください。"}), 400
    if not applicant:
        return jsonify({"message": "申請者を入力してください。"}), 400

    try:
        request_date = datetime.strptime(request_date_raw, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return jsonify({"message": "申請日は YYYY-MM-DD 形式で入力してください。"}), 400

    project = (
        Project.query.options(joinedload(Project.departments))
        .filter(Project.code == project_code)
        .first()
    )
    if not project:
        return jsonify({"message": f"プロジェクトコード {project_code} は存在しません。"}), 404

    try:
        _validate_app_type(project, app_type)
    except ValueError as exc:
        return jsonify({"message": str(exc)}), 400

    if custom_request_id:
        exists = Application.query.filter(Application.request_id == custom_request_id).first()
        if exists:
            return jsonify({"message": f"申請ID {custom_request_id} は既に登録されています。"}), 409
        request_id = custom_request_id
    else:
        request_id = _generate_request_id()

    project_label = project.name or project.code
    doc_name = f"{project_label} - {app_type}"

    status = "承認不要" if app_type in APPLICANT_ONLY_TYPES else "承認待ち"
    next_approver, current_dept_idx, current_level = _compute_next_approver(project, app_type)

    application = Application(
        request_id=request_id,
        doc_name=doc_name,
        applicant=applicant,
        request_date=request_date,
        app_type=app_type,
        status=status,
        description=description or None,
        attachment=attachments_raw or None,
        next_approver=next_approver,
        current_dept_idx=current_dept_idx,
        current_level=current_level,
        project=project,
    )
    db.session.add(application)
    db.session.commit()

    payload = application.to_dict()
    payload["project"] = project.to_dict(with_departments=True)
    return jsonify(payload), 201

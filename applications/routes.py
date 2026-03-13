from __future__ import annotations

import os
from datetime import datetime, timedelta
import shutil
from pathlib import Path
from typing import Iterable, List, Sequence, Set

from flask import (
    abort,
    current_app,
    flash,
    jsonify,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from sqlalchemy import case, or_
from sqlalchemy.orm import joinedload
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from extensions import db
from models import Application, Project, ApplicationAudit, Department, System, SystemOwner
from utils.auth import login_required, roles_required, user_has_role
from utils.notifications import notify_next_approver, notify_next_approver_slack_only
from utils.workflow import (
    APP_TYPES_BY_DEVTYPE,
    WorkflowEntry,
    build_workflow_entries,
    get_app_type_sequence,
)

from . import bp

DRAFT = "下書き"
SUBMITTED = "申請中"
PENDING = "承認待ち"
APPROVED = "承認済み"
COMPLETED = "完了"
REMANDED = "差戻し"
REJECTED = "却下"

ATTACHMENT_SEPARATOR = "|"
ATTACHMENT_REQUIRED_MESSAGE = "\u6dfb\u4ed8\u30d5\u30a1\u30a4\u30eb\u30921\u4ef6\u4ee5\u4e0a\u9078\u629e\u3057\u3066\u304f\u3060\u3055\u3044\u3002"

ROLE_LABELS = {
    "system_gm": "GM",
    "system_dm": "DM",
    "initiative_gm": "GM",
    "initiative_dm": "DM",
    "department_gm": "GM",
    "department_dm": "DM",
    "system_owner": "-",
}
APPROVED_EVENT_KEYWORDS = ("承認", "完了")


def _nulls_last(column):
    return case((column.is_(None), 1), else_=0)


def _get_sequence(project: Project) -> Sequence[str]:
    return get_app_type_sequence(project.dev_type)


FINAL_STATUSES = {APPROVED, COMPLETED}
UNFINISHED_STATUSES = {SUBMITTED, PENDING, REMANDED}


def _existing_app_types(project: Project) -> Set[str]:
    rows = (
        Application.query.with_entities(Application.app_type, Application.status)
        .filter(Application.project_id == project.id)
        .all()
    )
    return {row[0] for row in rows if row[0] and row[1] in FINAL_STATUSES}


def _next_app_types(project: Project) -> List[str]:
    sequence = list(_get_sequence(project))
    if not sequence:
        return []

    existing = _existing_app_types(project)
    for app_type in sequence:
        if app_type not in existing:
            return [app_type]
    return []


def _has_unfinished_application(project: Project, app_type: str) -> bool:
    return (
        Application.query.filter(
            Application.project_id == project.id,
            Application.app_type == app_type,
            Application.status.in_(UNFINISHED_STATUSES),
        ).first()
        is not None
    )


def _build_workflow_entries_for_project(
    project: Project, app_type: str, applicant: str | None = None
) -> List[WorkflowEntry]:
    dept_label = _first_project_department_label(project)
    owner_name = ""
    if project.system_owner and project.system_owner.name:
        owner_name = (project.system_owner.name or "").strip()
    elif project.owner:
        owner_name = (project.owner or "").strip()

    if app_type == "要件定義":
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
    entries = build_workflow_entries(project, app_type, system_codes)

    # 申請者とシステム担当者が異なる場合は、システム担当者を最初のステップに追加
    applicant = (applicant or "").strip()

    if owner_name and applicant and owner_name != applicant:
        entries = [
            WorkflowEntry(
                role="system_owner",
                name=owner_name,
                department_name=dept_label,
            )
        ] + entries

    return entries


def _first_project_department_label(project: Project) -> str:
    # システム部門コードが設定されていれば優先して「システム」とする
    sys_codes = current_app.config.get("SYSTEM_APPROVAL_DEPARTMENT_CODES")
    if sys_codes:
        return "システム"
    dept: Department | None = (project.departments or [None])[0]
    if not dept:
        return "-"
    return dept.name or dept.code or "-"


def _format_role(role: str) -> str:
    return ROLE_LABELS.get(role, role)


def _build_workflow_template(project: Project, app_type: str, applicant: str | None = None) -> List[dict[str, str]]:
    entries = _build_workflow_entries_for_project(project, app_type, applicant)
    departments = {dept.code: dept for dept in (project.departments or [])}
    template: List[dict[str, str]] = [
        {
            "dept_label": _first_project_department_label(project),
            "role_label": "-",
            "approver": applicant or "-",
        }
    ]
    for entry in entries:
        if getattr(entry, "auto_skip", False):
            continue
        dept_name = entry.department_name
        if not dept_name and entry.department_code:
            dept = departments.get(entry.department_code)
            if dept:
                dept_name = dept.name
        template.append(
            {
                "dept_label": dept_name or entry.department_code or "-",
                "role_label": _format_role(entry.role),
                "approver": entry.name or "-",
            }
        )
    return template


def _workflow_status_label(application: Application, index: int, approved: bool) -> str:
    status = application.status or ""
    current_level = application.current_level or 0

    if approved:
        return "承認済み"
    if status == DRAFT:
        return "下書き"
    if status in {SUBMITTED, PENDING, REMANDED}:
        if index < current_level:
            return "承認済み"
        if index == current_level:
            return status
        return "未着手"
    if status in {APPROVED, COMPLETED}:
        return "承認済み"
    if status == REJECTED:
        if index < current_level:
            return "承認済み"
        if index == current_level:
            return status
    return status or "未着手"


def _editable_statuses() -> Set[str]:
    custom = current_app.config.get("EDITABLE_APPLICATION_STATUSES")
    if custom:
        return set(custom)
    return {DRAFT, SUBMITTED, REMANDED}


def _incomplete_project_ids() -> list[int]:
    """
    完了していないプロジェクトのID一覧を返す。
    定義されたシーケンスの全ステップが完了している場合のみ完了とみなす。
    シーケンス未定義の場合は、申請が存在しない、または未完了の申請がある場合を未完了とする。
    """
    projects = Project.query.options(joinedload(Project.applications)).all()
    incomplete: list[int] = []
    for project in projects:
        seq = list(_get_sequence(project))
        apps = list(project.applications or [])
        if seq:
            done_types = {app.app_type for app in apps if (app.status or "") in FINAL_STATUSES}
            if any(step not in done_types for step in seq):
                incomplete.append(project.id)
        else:
            # シーケンス未定義: 申請なし、未完了あり、または1件のみの完了は未完了扱いにして残す
            if (
                not apps
                or any((app.status or "") not in FINAL_STATUSES for app in apps)
                or len(apps) <= 1
            ):
                incomplete.append(project.id)
    return incomplete


def _user_can_edit(application: Application) -> bool:
    user = session.get("user") or {}
    if not user:
        return False
    if user.get("is_admin"):
        return True
    applicant = application.applicant or ""
    return applicant and applicant in {(user.get("name") or ""), (user.get("email") or "")}


def _user_can_approve(application: Application) -> bool:
    if application.status not in {PENDING, REMANDED}:
        return False
    if not user_has_role("approver"):
        return False
    user = session.get("user") or {}
    if user.get("is_admin"):
        return True
    next_actor = (application.next_approver or "").strip()
    if not next_actor:
        return False
    candidates = {
        (user.get("name") or "").strip(),
        (user.get("email") or "").strip(),
    }
    candidates = {value for value in candidates if value}
    return next_actor in candidates


def _attachment_dir(request_id: str) -> Path:
    root = Path(current_app.config["UPLOAD_FOLDER"])
    return (root / request_id).resolve()


def _build_attachment_filename(request_id: str, index: int, original: str) -> str:
    base = secure_filename(original) or f"attachment_{index}"
    stem, ext = os.path.splitext(base)
    if len(base) > 80:
        allowed_stem = max(10, 80 - len(ext))
        stem = stem[:allowed_stem].rstrip("_.-") or f"file_{index}"
    return f"{request_id}_{index:02d}_{stem}{ext}"


def _save_attachments(
    request_id: str,
    files: Sequence[FileStorage],
    *,
    start_index: int = 1,
) -> List[str]:
    valid = [file for file in files if file and file.filename]
    if not valid:
        return []

    max_count = current_app.config.get("MAX_ATTACHMENTS", 5)
    allowed_ext = current_app.config.get("ATTACHMENT_ALLOWED_EXTENSIONS") or ()

    upload_dir = _attachment_dir(request_id)
    upload_dir.mkdir(parents=True, exist_ok=True)

    saved_entries: list[str] = []
    saved_files: list[Path] = []
    try:
        for index, storage in enumerate(valid, start=start_index):
            label = storage.filename.strip()
            if not label:
                continue
            ext = os.path.splitext(label)[1].lstrip(".").lower()
            if allowed_ext and ext not in allowed_ext:
                raise ValueError(
                    f"添付ファイル「{label}」は許可されていない拡張子です。"
                )
            filename = _build_attachment_filename(request_id, index, label)
            target = upload_dir / filename
            storage.save(target)
            saved_files.append(target)
            saved_entries.append(f"{filename}{ATTACHMENT_SEPARATOR}{label}")
    except Exception:
        for path in saved_files:
            if path.exists():
                path.unlink()
        if upload_dir.exists() and not any(upload_dir.iterdir()):
            upload_dir.rmdir()
        raise

    return saved_entries


def _remove_attachment_folder(request_id: str) -> None:
    target = _attachment_dir(request_id)
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)


def _describe_attachments(application: Application) -> List[dict[str, str]]:
    raw = (application.attachment or "").splitlines()
    descriptors: list[dict[str, str]] = []
    for line in raw:
        line = line.strip()
        if not line:
            continue
        if ATTACHMENT_SEPARATOR in line:
            stored, label = line.split(ATTACHMENT_SEPARATOR, 1)
        else:
            stored, label = line, line
        descriptors.append({"stored": stored, "label": label})
    return descriptors


def _collect_statuses() -> List[str]:
    rows = (
        db.session.query(Application.status)
        .distinct()
        .order_by(Application.status.asc())
        .all()
    )
    if rows:
        return [row[0] for row in rows if row[0]]
    return [DRAFT, SUBMITTED, PENDING, APPROVED, COMPLETED, REMANDED, REJECTED]


@bp.route("/")
@login_required
@roles_required("applicant", "admin")
def list_applications():
    return render_template("applications.html", **_build_applications_list_context())


@bp.route("/list2")
@login_required
@roles_required("applicant", "admin")
def list_applications2():
    return render_template("applications2.html", **_build_applications_list_context())


def _build_applications_list_context() -> dict:
    status = (request.args.get("status") or "").strip()
    keyword = (request.args.get("keyword") or "").strip()
    project_code = (request.args.get("project") or "").strip()
    user = session.get("user") or {}
    owner_param = request.args.get("owner")
    owner_filter_name = ""
    owner_filter_id: int | None = None
    owner_param_provided = owner_param is not None

    # デフォルト: ログイン者がシステム担当者に存在すればそのID
    if owner_param is None:
        default_owner = SystemOwner.query.filter(SystemOwner.name == (user.get("name") or "").strip()).first()
        if default_owner:
            owner_filter_id = default_owner.id
    else:
        try:
            owner_filter_id = int(owner_param)
        except (TypeError, ValueError):
            owner_filter_name = (owner_param or "").strip()

    exclude_vals = request.args.getlist("exclude_completed")
    if exclude_vals:
        last_val = (exclude_vals[-1] or "").lower()
        exclude_completed = last_val not in {"0", "", "false"}
    else:
        exclude_completed = True

    query = (
        Application.query.options(joinedload(Application.project).joinedload(Project.system_owner))
        .outerjoin(Project)
        .outerjoin(SystemOwner, Project.system_owner)
    )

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
                    Application.description.ilike(like),
                    Project.code.ilike(like),
                    Project.name.ilike(like),
                )
            )
        )

    if owner_filter_id is not None:
        query = query.filter(Project.system_owner_id == owner_filter_id)
    elif owner_filter_name:
        query = query.filter(SystemOwner.name == owner_filter_name)

    if project_code:
        query = query.filter(Project.code == project_code)

    if exclude_completed:
        incomplete_ids = _incomplete_project_ids()
        if incomplete_ids:
            query = query.filter(Application.project_id.in_(incomplete_ids))
        else:
            query = query.filter(Application.id == 0)

    applications = (
        query.order_by(
            _nulls_last(Application.request_date),
            Application.request_date.desc(),
            Application.id.desc(),
        ).all()
    )

    pending_count = Application.query.filter(Application.status == "承認待ち").count()
    draft_count = Application.query.filter(Application.status == "下書き").count()
    system_owners = SystemOwner.query.order_by(SystemOwner.id).all()
    projects = Project.query.order_by(Project.code).all()
    statuses = _collect_statuses()
    return {
        "applications": applications,
        "statuses": statuses,
        "selected_status": status,
        "keyword": keyword,
        "owner_filter_id": owner_filter_id,
        "owner_filter_name": owner_filter_name,
        "owner_param_provided": owner_param_provided,
        "exclude_completed": exclude_completed,
        "pending_count": pending_count,
        "draft_count": draft_count,
        "system_owners": system_owners,
        "projects": projects,
        "selected_project_code": project_code,
    }


@bp.route("/new")
@login_required
@roles_required("applicant", "admin")
def new_application():
    user = session.get("user") or {}
    max_attachments = current_app.config.get("MAX_ATTACHMENTS", 5)
    return render_template(
        "new_application.html",
        user=user,
        max_attachments=max_attachments,
    )


@bp.route("/detail")
@login_required
def application_detail():
    request_id = (request.args.get("id") or "").strip()
    if not request_id:
        abort(404)

    application = (
        Application.query.options(
            joinedload(Application.project).joinedload(Project.departments),
            joinedload(Application.audit_events),
        )
        .filter(Application.request_id == request_id)
        .first_or_404()
    )
    can_edit = _user_can_edit(application) and application.status in _editable_statuses()
    can_approve = _user_can_approve(application)

    workflow_entry_template: List[dict[str, str]] = []
    audit_items: List[dict] = []
    if application.project:
        workflow_entry_template = _build_workflow_template(
            application.project,
            application.app_type,
            application.applicant,
        )
        audit_events = list(application.audit_events or [])
        for event in audit_events:
            raw_note = event.note or ""
            if "|||" in raw_note:
                note_parts = raw_note.split("|||")
                dept_label = note_parts[0] if len(note_parts) > 0 else "-"
                role_label = note_parts[1] if len(note_parts) > 1 else ""
                remark = note_parts[2] if len(note_parts) > 2 else ""
            else:
                dept_label = "-"
                role_label = ""
                remark = raw_note
            event_entry = {
                "type": "event",
                "dept_label": dept_label or "-",
                "role_label": role_label or "",
                "actor": event.actor or "",
                "action": event.action,
                "timestamp": event.timestamp,
                "remark": remark or "",
            }

            audit_items.append(event_entry)

    return render_template(
        "application_detail.html",
        application=application,
        attachments=_describe_attachments(application),
        can_edit=can_edit,
        can_approve=can_approve,
        audit_items=audit_items,
        workflow_entry_template=workflow_entry_template,
        timedelta=timedelta,
    )


@bp.route("/edit/<string:request_id>")
@login_required
@roles_required("applicant", "admin")
def edit_application(request_id: str):
    application = (
        Application.query.options(
            joinedload(Application.project).joinedload(Project.departments)
        )
        .filter(Application.request_id == request_id)
        .first_or_404()
    )

    if not _user_can_edit(application) or application.status not in _editable_statuses():
        abort(403)

    attachments = _describe_attachments(application)
    max_attachments = current_app.config.get("MAX_ATTACHMENTS", 5)
    remaining = max(0, max_attachments - len(attachments))

    return render_template(
        "edit_application.html",
        application=application,
        attachments=attachments,
        max_attachments=max_attachments,
        remaining_slots=remaining,
    )


@bp.get("/api/applications/<string:request_id>")
@login_required
def api_application_detail(request_id: str):
    application = (
        Application.query.options(
            joinedload(Application.project).joinedload(Project.departments),
            joinedload(Application.audit_events),
        )
        .filter(Application.request_id == request_id)
        .first_or_404()
    )
    payload = application.to_dict(with_audit=True)
    if application.project:
        payload["project"] = application.project.to_dict(with_departments=True)
    payload["attachments"] = _describe_attachments(application)
    return jsonify(payload)


@bp.post("/api/applications/<string:request_id>/push-next-approver")
@login_required
@roles_required("applicant", "admin")
def api_push_next_approver(request_id: str):
    application = (
        Application.query.options(joinedload(Application.project))
        .filter(Application.request_id == request_id)
        .first_or_404()
    )
    if not (application.next_approver or "").strip():
        return jsonify({"message": "次承認者が未設定のため通知できません。"}), 400

    ok = notify_next_approver_slack_only(application, application.next_approver)
    if not ok:
        return jsonify({"message": "Slack DM通知に失敗しました。"}), 500

    dept_label = _first_project_department_label(application.project) if application.project else "-"
    note = f"{dept_label}|||-|||Push通知(DM)"
    audit = ApplicationAudit(
        application=application,
        action="Push通知",
        actor=((session.get("user") or {}).get("name") or (session.get("user") or {}).get("email") or ""),
        note=note,
    )
    db.session.add(audit)
    db.session.commit()

    return jsonify({"ok": True, "message": "次承認者へSlack DMを送信しました。"})


@bp.get("/api/applications/workflow-preview")
@login_required
def api_workflow_preview():
    project_code = (request.args.get("projectCode") or "").strip()
    app_type = (request.args.get("appType") or "").strip()
    applicant = (request.args.get("applicant") or "").strip()
    if not project_code or not app_type:
        return jsonify({"entries": []})
    project = (
        Project.query.options(joinedload(Project.departments))
        .filter(Project.code == project_code)
        .first()
    )
    if not project:
        return jsonify({"entries": []}), 404
    if not applicant:
        user = session.get("user") or {}
        applicant = (user.get("name") or user.get("email") or "").strip()
    entries = _build_workflow_template(project, app_type, applicant)
    return jsonify({"entries": entries})


@bp.get("/api/applications/next-types/<string:project_code>")
@login_required
def api_next_app_types(project_code: str):
    project = (
        Project.query.options(joinedload(Project.departments))
        .filter(Project.code == project_code)
        .first_or_404()
    )
    sequence = list(_get_sequence(project))
    allowed = _next_app_types(project)
    return jsonify(
        {
            "projectCode": project.code,
            "devType": project.dev_type,
            "allowedTypes": allowed,
            "sequence": sequence,
        }
    )


@bp.get("/attachments/<string:request_id>/<int:index>")
@login_required
def download_attachment(request_id: str, index: int):
    application = Application.query.filter(Application.request_id == request_id).first_or_404()
    descriptors = _describe_attachments(application)
    if index < 1 or index > len(descriptors):
        abort(404)
    descriptor = descriptors[index - 1]
    directory = _attachment_dir(request_id)
    file_path = directory / descriptor["stored"]
    if not file_path.exists():
        abort(404)
    return send_from_directory(
        directory,
        descriptor["stored"],
        as_attachment=True,
        download_name=descriptor["label"],
    )


def _validate_app_type(project: Project, app_type: str) -> None:
    sequence = _get_sequence(project)
    if sequence and app_type not in sequence:
        raise ValueError(f"申請種別「{app_type}」は開発区分「{project.dev_type}」では選択できません。")

    allowed_next = _next_app_types(project)
    if allowed_next and app_type not in allowed_next:
        allowed_label = "、".join(allowed_next)
        raise ValueError(f"次に申請できる種別は「{allowed_label}」のみです。")

    if not allowed_next and sequence:
        raise ValueError("このプロジェクトはすべてのステップを完了しています。")

    if _has_unfinished_application(project, app_type):
        raise ValueError("同じ申請種別で承認中の申請があります。完了するまで次の申請はできません。")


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


def _parse_payload():
    if request.is_json:
        data = request.get_json(silent=True) or {}
        files: List[FileStorage] = []
    else:
        data = request.form.to_dict()
        files = request.files.getlist("attachments") or []

    files = [
        storage
        for storage in files
        if storage and getattr(storage, "filename", "").strip()
    ]
    return data, files


@bp.post("/api/applications")
@login_required
@roles_required("applicant", "admin")
def api_create_application():
    data, files = _parse_payload()

    project_code = (data.get("projectCode") or data.get("project") or "").strip()
    app_type = (data.get("appType") or "").strip()
    applicant = (data.get("applicant") or "").strip()
    request_date_raw = (data.get("requestDate") or "").strip()
    description = (data.get("description") or "").strip()
    system_id_raw = (data.get("systemId") or "").strip()
    custom_request_id = (data.get("requestId") or "").strip()
    save_mode = (data.get("saveMode") or "submit").lower()

    if not project_code:
        return jsonify({"message": "プロジェクトコードは必須です。"}), 400
    if not app_type:
        return jsonify({"message": "申請種別は必須です。"}), 400
    if not applicant:
        return jsonify({"message": "申請者は必須です。"}), 400

    system = None
    if system_id_raw:
        try:
            system_id_val = int(system_id_raw)
        except ValueError:
            return jsonify({"message": "システムIDは数値で指定してください。"}), 400
        system = System.query.filter(System.id == system_id_val).first()
        if not system:
            return jsonify({"message": "指定されたシステムが存在しません。"}), 404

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
        return jsonify({"message": f"プロジェクトコード「{project_code}」は存在しません。"}), 404
    if system:
        project.system = system


    try:
        _validate_app_type(project, app_type)
    except ValueError as exc:
        return jsonify({"message": str(exc)}), 400

    if custom_request_id:
        exists = Application.query.filter(Application.request_id == custom_request_id).first()
        if exists:
            return jsonify({"message": f"申請ID「{custom_request_id}」は既に登録済みです。"}), 409
        request_id = custom_request_id
    else:
        request_id = _generate_request_id()

    workflow_entries = _build_workflow_entries_for_project(project, app_type, applicant)
    if save_mode == "draft":
        status = DRAFT
        next_approver = None
        current_dept_idx = None
        current_level = None
    else:
        if workflow_entries:
            status = PENDING
            next_approver = workflow_entries[0].name
            current_dept_idx = 0
            current_level = 0
        else:
            status = COMPLETED
            next_approver = None
            current_dept_idx = None
            current_level = None

    attachment_entries: list[str] = []
    if files:
        max_count = current_app.config.get("MAX_ATTACHMENTS", 5)
        if len(files) > max_count:
            return jsonify({"message": f"添付は最大 {max_count} 件までです。"}), 400
        try:
            attachment_entries = _save_attachments(request_id, files)
        except ValueError as exc:
            return jsonify({"message": str(exc)}), 400

    project_label = project.name or project.code
    doc_name = f"{project_label} - {app_type}"

    application = Application(
        request_id=request_id,
        doc_name=doc_name,
        applicant=applicant,
        request_date=request_date,
        app_type=app_type,
        status=status,
        description=description or None,
        attachment="\n".join(attachment_entries) if attachment_entries else None,
        next_approver=next_approver,
        current_dept_idx=current_dept_idx,
        current_level=current_level,
        project=project,
    )
    db.session.add(application)
    db.session.commit()

    # 申請時の監査ログを1行追加（部門=申請者の部門、役職は「-」）
    if save_mode != "draft":
        dept_label = _first_project_department_label(project)
        audit_note = f"{dept_label}|||{'-'}|||{description}"
        audit = ApplicationAudit(application=application, action="申請", actor=applicant, note=audit_note)
        db.session.add(audit)
        db.session.commit()

        if application.next_approver:
            notify_next_approver(application, application.next_approver)

    if save_mode == "draft":
        flash(f"申請ID「{request_id}」の下書きを保存しました。", "success")
    else:
        flash(f"申請ID「{request_id}」を登録しました。", "success")

    payload = application.to_dict()
    payload["project"] = project.to_dict(with_departments=True)
    payload["attachments"] = _describe_attachments(application)
    return jsonify(payload), 201


@bp.post("/api/applications/<string:request_id>/update")
@login_required
@roles_required("applicant", "admin")
def api_update_application(request_id: str):
    application = (
        Application.query.options(joinedload(Application.project))
        .filter(Application.request_id == request_id)
        .first_or_404()
    )

    if not _user_can_edit(application):
        return jsonify({"message": "申請者のみ編集できます。"}), 403
    if application.status not in _editable_statuses():
        return jsonify({"message": "承認開始後は編集できません。"}), 400

    data, files = _parse_payload()
    action = (data.get("action") or "update").strip().lower()
    description = (data.get("description") or "").strip()
    request_date_raw = (data.get("requestDate") or "").strip()

    if request_date_raw:
        try:
            application.request_date = datetime.strptime(request_date_raw, "%Y-%m-%d").date()
        except (ValueError, TypeError):
            return jsonify({"message": "申請日は YYYY-MM-DD 形式で入力してください。"}), 400

    application.description = description or None

    existing = _describe_attachments(application)
    max_attachments = current_app.config.get("MAX_ATTACHMENTS", 5)

    if files:
        if len(existing) + len(files) > max_attachments:
            return jsonify({"message": f"添付は最大 {max_attachments} 件までです。"}), 400
        try:
            new_entries = _save_attachments(
                request_id,
                files,
                start_index=len(existing) + 1,
            )
        except ValueError as exc:
            return jsonify({"message": str(exc)}), 400

        raw_existing = [
            f"{item['stored']}{ATTACHMENT_SEPARATOR}{item['label']}" for item in existing
        ]
        combined = raw_existing + new_entries
        application.attachment = "\n".join(combined)

    submit_requested = action == "submit"
    if submit_requested:
        if application.status not in {DRAFT, REMANDED}:
            return jsonify({"message": "下書きまたは差戻し状態のみ提出できます。"}), 400
        workflow_entries = _build_workflow_entries_for_project(
            application.project, application.app_type, application.applicant
        )
        if workflow_entries:
            application.status = PENDING
            application.next_approver = workflow_entries[0].name
            application.current_dept_idx = 0
            application.current_level = 0
        else:
            application.status = COMPLETED
            application.next_approver = None
            application.current_dept_idx = None
            application.current_level = None
        dept_label = _first_project_department_label(application.project)
        audit_note = f"{dept_label}|||{'-'}|||"
        audit = ApplicationAudit(application=application, action="申請", actor=application.applicant, note=audit_note)
        db.session.add(audit)

    db.session.commit()

    if submit_requested and application.next_approver:
        notify_next_approver(application, application.next_approver)

    if submit_requested:
        flash(f"申請ID「{request_id}」を提出しました。", "success")
    else:
        flash(f"申請ID「{request_id}」の内容を更新しました。", "success")

    payload = application.to_dict()
    payload["attachments"] = _describe_attachments(application)
    return jsonify(payload)


@bp.delete("/api/applications/<string:request_id>")
@login_required
@roles_required("applicant", "admin")
def api_delete_application(request_id: str):
    application = Application.query.filter(Application.request_id == request_id).first_or_404()
    if application.status != DRAFT:
        return jsonify({"message": "下書き状態の申請のみ削除できます。"}), 400
    if not _user_can_edit(application):
        return jsonify({"message": "申請者のみ削除できます。"}), 403

    _remove_attachment_folder(request_id)
    db.session.delete(application)
    db.session.commit()
    flash(f"申請ID「{request_id}」を削除しました。", "success")
    return jsonify({"deleted": True})

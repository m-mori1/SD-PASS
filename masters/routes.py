from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Iterable, List, Sequence

from flask import abort, current_app, jsonify, redirect, render_template, request, session, url_for
from sqlalchemy import create_engine, or_, text
from sqlalchemy.orm import joinedload

from extensions import db
from models import Application, Department, Project, System, SystemOwner
from utils.auth import login_required, user_has_role
from utils.workflow import APP_TYPES_BY_DEVTYPE
from . import bp


_external_department_engine = None
_external_department_uri = None


def _json_error(message: str, status: int = 400):
    response = jsonify({"message": message})
    response.status_code = status
    return response


def _dedupe_preserve_order(items: Iterable[str]) -> List[str]:
    seen = set()
    result: List[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _parse_date(value: str | None, field: str) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"{field} must be in YYYY-MM-DD format.")


DEV_TYPE_PREFIX = {
    "\u958b\u767a": "DEV",  # ??
    "\u4fdd\u5b88": "MNT",  # ??
    "\u5185\u88fd": "INT",  # ??
}
def _generate_project_code(fiscal_year: str, dev_type: str) -> str:
    year = (fiscal_year or "")[:4] or datetime.utcnow().strftime("%Y")
    prefix = DEV_TYPE_PREFIX.get(dev_type, "OTH")
    like_pattern = f"{year}-{prefix}-%"

    last_code_row = (
        db.session.query(Project.code)
        .filter(Project.code.like(like_pattern))
        .order_by(Project.code.desc())
        .first()
    )
    if last_code_row:
        last_code = last_code_row[0]
        try:
            sequence = int(last_code.split("-")[-1]) + 1
        except ValueError:
            sequence = 1
    else:
        sequence = 1
    return f"{year}-{prefix}-{sequence:03d}"


def _load_departments_for_codes(codes: Sequence[str]) -> List[Department]:
    codes = [code.strip() for code in codes if code]
    codes = _dedupe_preserve_order(codes)
    if not codes:
        return []

    departments = Department.query.filter(Department.code.in_(codes)).all()
    found_map = {dept.code: dept for dept in departments}
    missing = [code for code in codes if code not in found_map]
    if missing:
        external = {d["code"]: d for d in _fetch_external_departments()}
        created: list[Department] = []
        still_missing: list[str] = []
        for code in missing:
            ext = external.get(code)
            if ext:
                dept = Department(code=ext["code"], name=ext["name"])
                db.session.add(dept)
                created.append(dept)
                found_map[code] = dept
            else:
                still_missing.append(code)
        if created:
            db.session.commit()
        if still_missing:
            raise ValueError("部門コード " + ", ".join(still_missing) + " が見つかりません。")
    return [found_map[code] for code in codes]


def _load_system_owner(owner_id: int | None) -> SystemOwner | None:
    if owner_id is None:
        return None
    return SystemOwner.query.filter(SystemOwner.id == owner_id).first()


def _load_system(system_id: int | None) -> System | None:
    if system_id is None:
        return None
    return System.query.filter(System.id == system_id).first()


def _get_department_engine():
    global _external_department_engine, _external_department_uri
    uri = current_app.config.get("DEPARTMENT_DB_URI")
    if not uri:
        raise RuntimeError("DEPARTMENT_DB_URI が設定されていません。config.py/.env を確認してください。")
    if _external_department_engine is None or uri != _external_department_uri:
        _external_department_engine = create_engine(uri)
        _external_department_uri = uri
    return _external_department_engine


def _fetch_external_departments():
    engine = _get_department_engine()
    query = text(
        """
        SELECT DepartmentCD, DepartmentName, DivmgrName, GrpmgrName
        FROM dbo.Department
        WHERE IsApprovalDept = 1
          AND DeleteDt IS NULL
        ORDER BY DepartmentCD
        """
    )
    with engine.connect() as conn:
        rows = conn.execute(query).fetchall()
    departments = []
    for row in rows:
        code = (row.DepartmentCD or "").strip()
        departments.append(
            {
                "code": code,
                "name": (row.DepartmentName or "").strip(),
                "div_manager": (row.DivmgrName or "").strip(),
                "group_manager": (row.GrpmgrName or "").strip(),
            }
        )
    return departments


def _default_owner_department_codes() -> list[str]:
    codes = current_app.config.get("SYSTEM_APPROVAL_DEPARTMENT_CODES") or []
    if isinstance(codes, str):
        codes = [code.strip() for code in codes.split(",") if code.strip()]
    return list(codes)


def _is_project_completed(project: Project) -> bool:
    """プロジェクトの完了判定。全ステップ完了のみ完了、それ以外は未完了。"""
    final_statuses = ("承認済み", "完了")
    apps = list(project.applications or [])
    sequence = APP_TYPES_BY_DEVTYPE.get(project.dev_type or "", [])

    if sequence:
        done_types = {app.app_type for app in apps if (app.status or "") in final_statuses}
        return all(step in done_types for step in sequence)

    # シーケンス未定義: 0件または1件のみ完了の場合は未完了扱い
    if not apps or len(apps) <= 1:
        return False
    return all((app.status or "") in final_statuses for app in apps)


@bp.route("/projects")
@login_required
def projects():
    can_edit = user_has_role("system_owner") or user_has_role("admin")
    user = session.get("user") or {}
    current_name = (user.get("name") or "").strip()
    systems = System.query.order_by(System.id.asc()).all()
    system_owners = SystemOwner.query.order_by(SystemOwner.id.asc()).all()
    from datetime import date
    current_year = date.today().year
    # プロジェクト新規作成と同じ年度セット（当年度〜+2年の12月期）
    fiscal_years = [
        f"{current_year}年12月期",
        f"{current_year + 1}年12月期",
        f"{current_year + 2}年12月期",
    ]
    current_fiscal = f"{current_year}年12月期"
    return render_template(
        "projects.html",
        can_edit=can_edit,
        current_user_name=current_name,
        systems=systems,
        system_owners=system_owners,
        current_year=current_year,
        current_fiscal=current_fiscal,
        fiscal_years=fiscal_years,
    )


@bp.route("/projects/new")
@login_required
def project_new():
    can_edit = user_has_role("system_owner") or user_has_role("admin")
    if not can_edit:
        return redirect(url_for("masters.projects"))
    user = session.get("user") or {}
    return render_template("project_new.html", can_edit=can_edit, current_user_name=user.get("name", ""))


@bp.route("/projects/detail")
@login_required
def project_detail():
    code = request.args.get("code")
    if not code:
        return redirect(url_for("masters.projects"))
    can_edit = user_has_role("system_owner") or user_has_role("admin")
    return render_template("project_detail.html", code=code, can_edit=can_edit)


@bp.route("/projects/edit")
@login_required
def project_edit():
    code = request.args.get("code")
    if not code:
        return redirect(url_for("masters.projects"))
    return render_template("projects_edit.html", code=code)


@bp.route("/orgs")
@login_required
def orgs():
    return redirect(url_for("masters.departments"))


@bp.route("/departments")
@login_required
def departments():
    error_message = None
    departments = []
    try:
        departments = _fetch_external_departments()
    except Exception as exc:  # noqa: BLE001
        error_message = str(exc)
    return render_template("departments.html", departments=departments, error_message=error_message)


@bp.route("/system-owners")
@login_required
def system_owners():
    return render_template("system_owners.html")


@bp.route("/systems")
@login_required
def systems():
    if not user_has_role("system_owner"):
        abort(403)
    can_edit = True
    return render_template("systems.html", can_edit=can_edit)


@bp.get("/api/departments")
@login_required
def api_list_departments():
    try:
        departments = _fetch_external_departments()
    except Exception as exc:  # noqa: BLE001
        return _json_error(str(exc), status=500)
    return jsonify(departments)


@bp.post("/api/departments")
@bp.put("/api/departments/<string:code>")
@bp.delete("/api/departments/<string:code>")
@login_required
def api_departments_not_allowed(code: str | None = None):
    abort(405)


@bp.get("/api/system_owners")
@login_required
def api_list_system_owners():
    owners = SystemOwner.query.order_by(SystemOwner.entra_id).all()
    return jsonify([owner.to_dict() for owner in owners])


@bp.get("/api/systems")
@login_required
def api_list_systems():
    if not user_has_role("system_owner"):
        return _json_error("権限がありません。", 403)
    systems = System.query.order_by(System.id.asc()).all()
    return jsonify([{"id": s.id, "name": s.name, "description": s.description} for s in systems])


@bp.post("/api/systems")
@login_required
def api_create_system():
    if not user_has_role("system_owner"):
        return _json_error("権限がありません。", 403)
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    description = (data.get("description") or "").strip()
    if not name:
        return _json_error("Name は必須です。")
    if System.query.filter(System.name == name).first():
        return _json_error("同名のシステムが既に存在します。", 409)
    system = System(name=name, description=description)
    db.session.add(system)
    db.session.commit()
    return jsonify({"id": system.id, "name": system.name, "description": system.description}), 201


@bp.put("/api/systems/<int:system_id>")
@login_required
def api_update_system(system_id: int):
    if not user_has_role("system_owner"):
        return _json_error("権限がありません。", 403)
    system = System.query.filter(System.id == system_id).first_or_404()
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    description = (data.get("description") or "").strip()
    if not name:
        return _json_error("Name は必須です。")
    duplicate = System.query.filter(System.name == name, System.id != system.id).first()
    if duplicate:
        return _json_error("同名のシステムが既に存在します。", 409)
    system.name = name
    system.description = description
    db.session.commit()
    return jsonify({"id": system.id, "name": system.name, "description": system.description})


@bp.post("/api/system_owners")
@login_required
def api_create_system_owner():
    data = request.get_json(silent=True) or {}
    entra_id = (data.get("entraId") or "").strip()
    name = (data.get("name") or "").strip()

    if not entra_id or not name:
        return _json_error("Entra ID と名称は必須です。")
    if SystemOwner.query.filter(SystemOwner.entra_id == entra_id).first():
        return _json_error(f"Entra ID {entra_id} は既に登録されています。", 409)

    owner = SystemOwner(entra_id=entra_id, name=name)
    db.session.add(owner)
    db.session.commit()
    return jsonify(owner.to_dict()), 201


@bp.put("/api/system_owners/<int:owner_id>")
@login_required
def api_update_system_owner(owner_id: int):
    owner = SystemOwner.query.filter(SystemOwner.id == owner_id).first_or_404()
    data = request.get_json(silent=True) or {}
    entra_id = (data.get("entraId") or "").strip()
    name = (data.get("name") or "").strip()

    if not entra_id or not name:
        return _json_error("Entra ID と名称は必須です。")

    duplicate = (
        SystemOwner.query.filter(SystemOwner.entra_id == entra_id, SystemOwner.id != owner.id)
        .first()
    )
    if duplicate:
        return _json_error(f"Entra ID {entra_id} は既に別の担当者に割り当てられています。", 409)

    owner.entra_id = entra_id
    owner.name = name
    db.session.commit()
    return jsonify(owner.to_dict())


@bp.delete("/api/system_owners/<int:owner_id>")
@login_required
def api_delete_system_owner(owner_id: int):
    owner = SystemOwner.query.filter(SystemOwner.id == owner_id).first_or_404()
    if owner.projects:
        return _json_error("この担当者に紐づくプロジェクトが存在するため削除できません。", 409)
    db.session.delete(owner)
    db.session.commit()
    return ("", 204)


FINAL_STATUSES = {"承認済み", "完了"}


def _project_has_open_steps(project: Project) -> bool:
    sequence = APP_TYPES_BY_DEVTYPE.get(project.dev_type or "", [])
    if not sequence:
        return True

    existing = {
        row[0]
        for row in Application.query.with_entities(Application.app_type, Application.status)
        .filter(Application.project_id == project.id, Application.status.in_(FINAL_STATUSES))
        .all()
        if row[0]
    }
    return any(app_type not in existing for app_type in sequence)


@bp.get("/api/projects")
@login_required
def api_list_projects():
    available_only = request.args.get("available") == "1"
    final_statuses = ("承認済み", "完了")
    fiscal_year = (request.args.get("fiscalYear") or "").strip()
    system_id_raw = (request.args.get("systemId") or "").strip()
    owner_name = (request.args.get("owner") or "").strip()
    state_filter = (request.args.get("state") or "").strip()  # completed / unfinished / ''
    system_id = None
    if system_id_raw:
        try:
            system_id = int(system_id_raw)
        except ValueError:
            system_id = None

    projects = (
        Project.query.options(
            joinedload(Project.departments),
            joinedload(Project.system_owner),
            joinedload(Project.system),
            joinedload(Project.applications),
        ).outerjoin(SystemOwner)
    )
    if fiscal_year:
        projects = projects.filter(Project.fiscal_year == fiscal_year)
    if system_id is not None:
        projects = projects.filter(Project.system_id == system_id)
    if owner_name:
        # システム担当者名に完全一致
        projects = projects.filter(SystemOwner.name == owner_name)
    projects = projects.order_by(Project.code.asc()).all()

    filtered: list[Project] = []
    for project in projects:
        is_completed = _is_project_completed(project)
        if state_filter == "completed" and not is_completed:
            continue
        if state_filter == "unfinished" and is_completed:
            continue
        project._state_completed = is_completed  # 後続のpayload生成用
        filtered.append(project)
    projects = filtered

    if available_only:
        filtered = []
        for project in projects:
            sequence = APP_TYPES_BY_DEVTYPE.get(project.dev_type or "", [])
            apps = project.applications or []
            # 進行中があれば候補に含める
            if any(app.status not in final_statuses for app in apps):
                filtered.append(project)
                continue
            # 必要ステップが未消化なら候補に含める
            if sequence:
                done_types = {app.app_type for app in apps if app.status in final_statuses}
                missing = any(step not in done_types for step in sequence)
                if missing:
                    filtered.append(project)
                    continue
                # 全ステップ完了なら除外
            else:
                # シーケンス定義が無ければ除外しない
                filtered.append(project)
        projects = filtered

    payload = []
    for project in projects:
        entry = project.to_dict()
        entry["applications"] = [{"status": app.status} for app in (project.applications or [])]
        is_completed = getattr(project, "_state_completed", _is_project_completed(project))
        entry["state"] = "completed" if is_completed else "unfinished"
        payload.append(entry)

    return jsonify(payload)


@bp.get("/api/projects/<string:code>")
@login_required
def api_get_project(code: str):
    project = (
        Project.query.options(
            joinedload(Project.departments),
            joinedload(Project.system_owner),
            joinedload(Project.system),
            joinedload(Project.applications).joinedload(Application.audit_events),
        )
        .filter(Project.code == code)
        .first_or_404()
    )

    payload = project.to_dict()
    app_rows = []
    final_statuses = ("承認済み", "完了")

    for app in project.applications or []:
        audits = list(app.audit_events or [])

        def _fmt_dt(dt_obj):
            if not dt_obj:
                return ""
            return (dt_obj + timedelta(hours=9)).strftime("%Y-%m-%d %H:%M:%S")

        submitted_at_dt = None
        if audits:
            submitted_at_dt = min((ae.timestamp for ae in audits), default=None)
        if not submitted_at_dt:
            submitted_at_dt = getattr(app, "created_at", None)
        if not submitted_at_dt and app.request_date:
            submitted_at_dt = datetime.combine(app.request_date, datetime.min.time())
        submitted_at = _fmt_dt(submitted_at_dt)

        completed_at_dt = None
        approved_events = [
            ae.timestamp
            for ae in audits
            if any(keyword in (ae.action or "") for keyword in ("承認", "完了"))
        ]
        if (app.status or "") in final_statuses:
            if approved_events:
                completed_at_dt = max(approved_events)
            else:
                if getattr(app, "updated_at", None):
                    completed_at_dt = app.updated_at
                elif app.request_date:
                    completed_at_dt = datetime.combine(app.request_date, datetime.min.time())
        completed_at = _fmt_dt(completed_at_dt)

        app_rows.append(
            {
                "requestId": app.request_id,
                "appType": app.app_type,
                "applicant": app.applicant or "",
                "requestDate": submitted_at,
                "status": app.status or "",
                "completedAt": completed_at,
            }
        )

    payload["applications"] = app_rows
    return jsonify(payload)

@bp.post("/api/projects")
@login_required
def api_create_project():
    data = request.get_json(silent=True) or {}

    fiscal_year = (data.get("fiscalYear") or "").strip()
    dev_type = (data.get("devType") or "").strip()
    name = (data.get("name") or "").strip()
    description = (data.get("description") or "").strip()
    release_date_raw = (data.get("releaseDate") or "").strip()
    created_on_raw = (data.get("createdOn") or "").strip()
    department_codes = data.get("departmentCodes") or []
    owner_id = data.get("systemOwnerId")
    system_id = data.get("systemId")
    explicit_code = (data.get("code") or "").strip()

    if not fiscal_year or not dev_type or not name or not release_date_raw:
        return _json_error("年度・開発区分・名称・リリース予定日の入力は必須です。")

    try:
        release_date = _parse_date(release_date_raw, "releaseDate")
        created_on = _parse_date(created_on_raw, "createdOn") or datetime.utcnow().date()
    except ValueError as exc:
        return _json_error(str(exc))

    department_codes = department_codes or _default_owner_department_codes()
    if not department_codes:
        return _json_error("オーナー部門が未選択です。設定を確認してください。")
    try:
        departments = _load_departments_for_codes(department_codes)
    except ValueError as exc:
        return _json_error(str(exc))

    owner = _load_system_owner(owner_id)
    if owner_id and not owner:
        return _json_error("指定されたシステム担当者が存在しません。", 404)

    system = _load_system(system_id)
    if system_id and not system:
        return _json_error("指定されたシステムが存在しません。", 404)

    code = explicit_code or _generate_project_code(fiscal_year, dev_type)
    if Project.query.filter(Project.code == code).first():
        return _json_error(f"プロジェクトコード {code} は既に登録されています。", 409)

    project = Project(
        code=code,
        fiscal_year=fiscal_year,
        dev_type=dev_type,
        name=name,
        description=description or None,
        created_on=created_on,
        release_date=release_date,
    )
    project.departments = departments
    project.system_owner = owner
    project.system = system
    project.owner = owner.name if owner else (data.get("owner") or "").strip() or None

    db.session.add(project)
    db.session.commit()
    return jsonify(project.to_dict()), 201


@bp.put("/api/projects/<string:code>")
@login_required
def api_update_project(code: str):
    project = (
        Project.query.options(
            joinedload(Project.departments),
            joinedload(Project.system_owner),
        )
        .filter(Project.code == code)
        .first_or_404()
    )

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    description = (data.get("description") or "").strip()
    release_date_raw = (data.get("releaseDate") or "").strip()
    department_codes = data.get("departmentCodes") or []
    owner_id = data.get("systemOwnerId")
    system_id = data.get("systemId")

    if not name or not release_date_raw:
        return _json_error("名称とリリース予定日は必須です。")

    try:
        release_date = _parse_date(release_date_raw, "releaseDate")
    except ValueError as exc:
        return _json_error(str(exc))

    department_codes = department_codes or _default_owner_department_codes()
    if not department_codes:
        return _json_error("オーナー部門が未選択です。設定を確認してください。")
    try:
        departments = _load_departments_for_codes(department_codes)
    except ValueError as exc:
        return _json_error(str(exc))

    owner = _load_system_owner(owner_id)
    if owner_id and not owner:
        return _json_error("指定されたシステム担当者が存在しません。", 404)

    system = _load_system(system_id)
    if system_id and not system:
        return _json_error("指定されたシステムが存在しません。", 404)

    project.name = name
    project.description = description or None
    project.release_date = release_date
    project.departments = departments
    project.system_owner = owner
    project.system = system
    project.owner = owner.name if owner else (data.get("owner") or "").strip() or None
    db.session.commit()
    return jsonify(project.to_dict())


@bp.delete("/api/projects/<string:code>")
@login_required
def api_delete_project(code: str):
    project = Project.query.filter(Project.code == code).first_or_404()
    if project.applications:
        return _json_error("このプロジェクトには申請データが存在するため削除できません。", 409)
    project.departments = []
    db.session.delete(project)
    db.session.commit()
    return ("", 204)

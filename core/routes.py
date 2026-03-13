from flask import render_template, session
from sqlalchemy import or_
from sqlalchemy.orm import joinedload

from models import Application, Project, SystemOwner
from utils.auth import login_required, roles_required
from utils.workflow import APP_TYPES_BY_DEVTYPE

from . import bp


FINAL_STATUSES = {"承認済み", "完了"}


@bp.route("/")
@login_required
def home():
    user = session.get("user")
    # 承認待ちはログインユーザーに紐づく件数のみをカウント（管理者は全件）
    pending_query = Application.query.filter(Application.status == "承認待ち")
    draft_applications = Application.query.filter(Application.status == "下書き").count()

    if user and not user.get("is_admin"):
        candidates = []
        name = (user.get("name") or "").strip()
        email = (user.get("email") or "").strip()
        if name:
            candidates.append(name)
        if email:
            candidates.append(email)
        if candidates:
            pending_query = pending_query.filter(Application.next_approver.in_(candidates))
        else:
            pending_query = pending_query.filter(False)

    pending_applications = pending_query.count()

    next_todos: list[str] = []

    # ToDoは「自分が担当」または「自分が申請したプロジェクト」に絞る
    owner_id = None
    applicant_candidates = []
    if user:
        if user.get("is_system_owner"):
            so = SystemOwner.query.filter_by(entra_id=(user.get("entra_id") or "").strip().lower()).first()
            if so:
                owner_id = so.id
        name = (user.get("name") or "").strip()
        email = (user.get("email") or "").strip()
        if name:
            applicant_candidates.append(name)
        if email:
            applicant_candidates.append(email)

    project_query = Project.query.options(joinedload(Project.applications)).order_by(Project.code.asc())
    filters = []
    if owner_id:
        filters.append(Project.system_owner_id == owner_id)
    if applicant_candidates:
        filters.append(Application.applicant.in_(applicant_candidates))
    if filters:
        project_query = project_query.outerjoin(Application).filter(or_(*filters)).distinct()

    projects = project_query.all()
    for project in projects:
        sequence = APP_TYPES_BY_DEVTYPE.get(project.dev_type or "", [])
        if not sequence:
            continue
        apps = project.applications or []
        # 進行中があれば次ToDoは提示しない
        if any(app.status not in FINAL_STATUSES for app in apps):
            continue
        done_types = {app.app_type for app in apps if app.status in FINAL_STATUSES}
        next_step = next((step for step in sequence if step not in done_types), None)
        if next_step:
            next_todos.append(f"{project.name} の「{next_step}」を申請してください。")
        if len(next_todos) >= 2:
            break

    stats = {
        "pending_applications": pending_applications,
        "draft_applications": draft_applications,
        "pending_approvals": pending_applications,
        "next_todos": next_todos,
    }
    return render_template("index.html", user=user, stats=stats)


@bp.route("/knowledge")
@login_required
def knowledge():
    user = session.get("user")
    return render_template("knowledge.html", user=user)


@bp.route("/system-specs")
@login_required
@roles_required("admin", "system_owner")
def system_specs():
    user = session.get("user")
    return render_template("system_specs.html", user=user)

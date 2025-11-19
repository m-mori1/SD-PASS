from flask import Flask, session
from sqlalchemy import or_

from config import Config
from extensions import db, init_extensions
from models import Application, ApplicationAudit, Department, Project, SystemOwner  # noqa: F401
from utils.auth import user_has_any_role, user_has_role

# Blueprints
from applications import bp as applications_bp
from approvals import bp as approvals_bp
from auth import bp as auth_bp
from completed import bp as completed_bp
from core import bp as core_bp
from masters import bp as masters_bp


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    # 拡張機能（SQLAlchemy, Migrate など）の初期化
    init_extensions(app)

    # Jinja2 で利用する共通変数を注入
    @app.context_processor
    def inject_globals():
        name = (app.config.get("SYSTEM_NAME") or "").strip()
        full = (app.config.get("SYSTEM_FULL_TITLE") or "").strip()

        display_name = name or "SD-PASS"
        subtitle = ""
        if full:
            if name and full.startswith(name):
                subtitle = full[len(name):].lstrip(" -　")
            elif full != name:
                subtitle = full

        def has_endpoint(endpoint: str) -> bool:
            return endpoint in app.view_functions

        def get_user_role_label():
            user = session.get("user") or {}
            if user.get("is_admin"):
                return "システム管理者"
            if user.get("is_system_owner"):
                return "システム担当者"
            if user.get("is_approver"):
                return "承認者"
            if user:
                return "申請者"
            return ""

        return {
            "system_name": display_name,
            "system_full_title": full,
            "system_subtitle": subtitle,
            "has_endpoint": has_endpoint,
            "user_has_role": user_has_role,
            "user_has_any_role": user_has_any_role,
            "user_role_label": get_user_role_label,
        }

    # Blueprint 登録
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(core_bp)
    app.register_blueprint(applications_bp, url_prefix="/applications")
    app.register_blueprint(approvals_bp, url_prefix="/approvals")
    app.register_blueprint(completed_bp, url_prefix="/completed")
    app.register_blueprint(masters_bp, url_prefix="/masters")

    @app.before_request
    def refresh_user_session_flags():
        user = session.get("user")
        if not user:
            return
        entra_id = (user.get("entra_id") or "").strip().lower()
        if not entra_id:
            return
        owner = SystemOwner.query.filter(SystemOwner.entra_id == entra_id).first()
        user["is_system_owner"] = bool(owner)
        user["is_admin"] = bool(owner.is_admin) if owner else False
        if owner and owner.name:
            user["name"] = owner.name

        if user.get("is_admin"):
            user["is_approver"] = True
        else:
            name = (user.get("name") or "").strip()
            email = (user.get("email") or "").strip()
            dept_match = False
            if name:
                dept_match = bool(
                    Department.query.filter(
                        or_(Department.gm == name, Department.dm == name)
                    ).first()
                )
            filters = []
            if name:
                filters.append(Application.next_approver == name)
            if email:
                filters.append(Application.next_approver == email)
            pending = False
            if filters:
                pending = bool(
                    db.session.query(Application.id)
                    .filter(or_(*filters))
                    .first()
                )
            user["is_approver"] = bool(dept_match or pending)

        session["user"] = user

    return app


# WSGI サーバーから呼び出されるエントリポイント
app = create_app()

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=8000)

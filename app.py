from flask import Flask

from config import Config
from extensions import init_extensions
from models import Application, ApplicationAudit, Department, Project  # noqa: F401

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

        return {
            "system_name": display_name,
            "system_full_title": full,
            "system_subtitle": subtitle,
            "has_endpoint": has_endpoint,
        }

    # Blueprint 登録
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(core_bp)
    app.register_blueprint(applications_bp, url_prefix="/applications")
    app.register_blueprint(approvals_bp, url_prefix="/approvals")
    app.register_blueprint(completed_bp, url_prefix="/completed")
    app.register_blueprint(masters_bp, url_prefix="/masters")

    return app


# WSGI サーバーから呼び出されるエントリポイント
app = create_app()

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=8000)

import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _is_truthy(value: str | None) -> bool:
    if not value:
        return False
    return value.strip().lower() in ("1", "true", "yes", "local", "on")


def _parse_extensions(raw_value: str) -> tuple[str, ...]:
    """
    Convert a comma separated string into a tuple of lower-case extensions.
    """
    items: list[str] = []
    for chunk in raw_value.split(","):
        ext = chunk.strip().lower()
        if ext:
            items.append(ext)
    return tuple(items)


class Config:
    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "devkey")
    APP_BASE_URL = os.environ.get("APP_BASE_URL", "http://localhost:8000")

    SYSTEM_NAME = os.environ.get("SYSTEM_NAME", "SD-PASS")
    SYSTEM_FULL_TITLE = os.environ.get(
        "SYSTEM_FULL_TITLE",
        "SD-PASS - システム開発プロセス承認システム",
    )

    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",   
        "mssql+pyodbc://bi:bi@mercury/SystemDevelopment"
        "?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Azure Entra ID 認証設定
    AZURE_TENANT_ID = os.environ.get("AZURE_TENANT_ID")
    AZURE_CLIENT_ID = os.environ.get("AZURE_CLIENT_ID")
    AZURE_CLIENT_SECRET = os.environ.get("AZURE_CLIENT_SECRET")
    AZURE_REDIRECT_URI = os.environ.get(
        "AZURE_REDIRECT_URI",
        "http://localhost:8000/auth/callback",
    )

    # 外部部門マスタ接続
    DEPARTMENT_DB_URI = os.environ.get(
        "DEPARTMENT_DB_URI",
        "mssql+pyodbc://bi:bi@mercury/AccountManagement"
        "?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes",
    )

    # 添付ファイル設定
    UPLOAD_FOLDER = os.environ.get(
        "UPLOAD_FOLDER",
        str((BASE_DIR / "data" / "uploads").resolve()),
    )
    MAX_ATTACHMENTS = int(os.environ.get("MAX_ATTACHMENTS", "5"))
    ATTACHMENT_ALLOWED_EXTENSIONS = _parse_extensions(
        os.environ.get(
            "ATTACHMENT_ALLOWED_EXTENSIONS",
            "pdf,doc,docx,xls,xlsx,ppt,pptx,zip,txt,png,jpg,jpeg",
        )
    )

    SYSTEM_APPROVAL_DEPARTMENT_CODES = os.environ.get(
        "SYSTEM_APPROVAL_DEPARTMENT_CODES",
        os.environ.get("SYSTEM_APPROVAL_DEPARTMENT_CODE", "D000013"),
    )

    # メール通知設定（未設定の場合は送信しない）
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "192.168.1.61")
    MAIL_PORT = os.environ.get("MAIL_PORT", "587")
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "true").lower() in ("1", "true", "yes")
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD")
    MAIL_FROM = os.environ.get("MAIL_FROM", "sys@sourcenext.com")
    SLACK_DM_ENABLED = _is_truthy(os.environ.get("SLACK_DM_ENABLED"))
    SLACK_BOT_TOKEN = os.environ.get("SLACK_BOT_TOKEN")
    SLACK_API_BASE_URL = os.environ.get("SLACK_API_BASE_URL", "https://slack.com/api")

    _local_hint = os.environ.get("APP_LOCAL_ENV")
    _flask_env = os.environ.get("FLASK_ENV", "").lower()
    IS_LOCAL_ENVIRONMENT = (
        _is_truthy(_local_hint)
        or _flask_env in ("dev", "development", "debug")
        or os.environ.get("ENV", "").lower() in ("dev", "development")
    )

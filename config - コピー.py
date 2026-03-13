import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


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
        "SD-PASS - 繧ｷ繧ｹ繝・Β髢狗匱繝励Ο繧ｻ繧ｹ謇ｿ隱阪す繧ｹ繝・Β",
    )

    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        "mssql+pyodbc://bi:bi@mercury/SystemDevelopment"
        "?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Azure Entra ID 隱崎ｨｼ險ｭ螳・
    AZURE_TENANT_ID = os.environ.get("AZURE_TENANT_ID")
    AZURE_CLIENT_ID = os.environ.get("AZURE_CLIENT_ID")
    AZURE_CLIENT_SECRET = os.environ.get("AZURE_CLIENT_SECRET")
    AZURE_REDIRECT_URI = os.environ.get(
        "AZURE_REDIRECT_URI",
        "http://localhost:8000/auth/callback",
    )

    # 螟夜Κ驛ｨ髢繝槭せ繧ｿ謗･邯・
    DEPARTMENT_DB_URI = os.environ.get(
        "DEPARTMENT_DB_URI",
        "mssql+pyodbc://bi:bi@mercury/AccountManagement"
        "?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes",
    )

    # 豺ｻ莉倥ヵ繧｡繧､繝ｫ險ｭ螳・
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

    # 繝｡繝ｼ繝ｫ騾夂衍險ｭ螳夲ｼ域悴險ｭ螳壹・蝣ｴ蜷医・騾∽ｿ｡縺励↑縺・ｼ・    MAIL_SERVER = os.environ.get("MAIL_SERVER", "192.168.1.61")
    MAIL_PORT = os.environ.get("MAIL_PORT", "587")
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "true").lower() in ("1", "true", "yes")
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD")
    MAIL_FROM = os.environ.get("MAIL_FROM", "sys@sourcenext.com")


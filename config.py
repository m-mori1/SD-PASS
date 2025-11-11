import os

from dotenv import load_dotenv


load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "devkey")
    APP_BASE_URL = os.environ.get("APP_BASE_URL", "http://localhost:8000")

    SYSTEM_NAME = "SD-PASS（仮称）"
    SYSTEM_FULL_TITLE = "SD-PASS（仮称） - システム開発プロセス承認システム"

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
        "mssql+pyodbc://bi:bi@regulus/AccountManagement"
        "?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes",
    )

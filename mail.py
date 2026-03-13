import smtplib
from email.message import EmailMessage
from typing import Iterable, List

from flask import current_app


def _to_list(value: str | Iterable[str]) -> List[str]:
    if isinstance(value, str):
        return [value]
    return [v for v in value if v]


def send_mail(to: str | Iterable[str], subject: str, body: str) -> bool:
    """
    簡易メール送信ヘルパー。
    MAIL_SERVER が未設定の場合は何もしないで False を返す。
    """
    cfg = current_app.config
    server = cfg.get("MAIL_SERVER")
    if not server:
        return False

    recipients = [addr for addr in _to_list(to) if addr]
    if not recipients:
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.get("MAIL_FROM") or cfg.get("MAIL_USERNAME") or "noreply@example.com"
    msg["To"] = ", ".join(recipients)
    msg.set_content(body)

    try:
        with smtplib.SMTP(server, int(cfg.get("MAIL_PORT", 25))) as s:
            if cfg.get("MAIL_USE_TLS"):
                s.starttls()
            username = cfg.get("MAIL_USERNAME")
            password = cfg.get("MAIL_PASSWORD")
            if username and password:
                s.login(username, password)
            s.send_message(msg)
        return True
    except Exception:
        # サイレントに失敗させる（ログは別途インフラ側でキャプチャ想定）
        return False

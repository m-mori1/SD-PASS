import smtplib
from email.mime.text import MIMEText
from typing import Iterable, List

from flask import current_app


def _to_list(value: str | Iterable[str]) -> List[str]:
    if isinstance(value, str):
        return [value]
    return [v for v in value if v]


def send_mail(to: str | Iterable[str], subject: str, body: str) -> bool:
    """
    シンプルなSMTP送信。プレーンテキストUTF-8で送る。
    MAIL_SERVER が未設定なら送信しない。
    """
    cfg = current_app.config
    server = (cfg.get("MAIL_SERVER") or "").strip()
    if not server:
        current_app.logger.info("[mail] MAIL_SERVER が未設定のため送信をスキップしました")
        return False

    recipients = [addr for addr in _to_list(to) if addr]
    if not recipients:
        current_app.logger.info("[mail] 宛先が空のため送信をスキップしました")
        return False

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = cfg.get("MAIL_FROM") or cfg.get("MAIL_USERNAME") or "noreply@example.com"
    msg["To"] = ", ".join(recipients)

    try:
        with smtplib.SMTP(server, int(cfg.get("MAIL_PORT", 25)), timeout=5) as smtp:
            if cfg.get("MAIL_USE_TLS"):
                try:
                    smtp.starttls()
                except smtplib.SMTPNotSupportedError as exc:
                    current_app.logger.warning("[mail] TLS not supported by %s: %s", server, exc)
            username = (cfg.get("MAIL_USERNAME") or "").strip()
            password = (cfg.get("MAIL_PASSWORD") or "").strip()
            if username and password:
                smtp.login(username, password)
            smtp.sendmail(msg["From"], recipients, msg.as_string())
        current_app.logger.info("[mail] sent to %s", msg["To"])
        return True
    except Exception as exc:  # noqa: BLE001
        current_app.logger.error("[mail] send failed: %s", exc)
        return False

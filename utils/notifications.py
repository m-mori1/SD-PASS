from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from flask import current_app, url_for
from sqlalchemy import create_engine, text

from models import Application, SystemOwner
from utils.mail import send_mail

_external_emp_engine = None
_external_emp_uri = None
_executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="mail-notify")


def _get_employee_engine():
    global _external_emp_engine, _external_emp_uri
    uri = current_app.config.get("DEPARTMENT_DB_URI")
    if not uri:
        return None
    if _external_emp_engine is None or uri != _external_emp_uri:
        _external_emp_engine = create_engine(uri)
        _external_emp_uri = uri
    return _external_emp_engine


def _lookup_email_from_regulus(recipient_name: str) -> str | None:
    engine = _get_employee_engine()
    if not engine:
        return None
    query = text(
        """
        SELECT TOP 1 AD
        FROM dbo.Employee WITH (NOLOCK)
        WHERE EmployeeName = :name
           OR EmployeeNameEn = :name
           OR REPLACE(REPLACE(EmployeeNameEn, '，', ','), ', ', ',') = :name_norm
        """
    )
    fallback_query = text(
        """
        SELECT TOP 1 AD
        FROM dbo.Employee WITH (NOLOCK)
        WHERE EmployeeName = :name
        """
    )
    try:
        name_norm = recipient_name.replace("，", ",").replace(", ", ",")
        with engine.connect() as conn:
            try:
                row = conn.execute(
                    query,
                    {"name": recipient_name, "name_norm": name_norm},
                ).first()
            except Exception:  # noqa: BLE001
                row = conn.execute(fallback_query, {"name": recipient_name}).first()
        if row:
            ad = (row.AD or "").strip()
            if ad:
                return f"{ad}@sourcenext.com"
    except Exception as exc:  # noqa: BLE001
        current_app.logger.error("[mail] lookup regulus failed: %s", exc)
    return None


def _resolve_email(recipient_name: str) -> str | None:
    if not recipient_name:
        return "AD@sourcenext.com"
    if "@" in recipient_name:
        return recipient_name
    email = _lookup_email_from_regulus(recipient_name)
    if email:
        return email
    owner = SystemOwner.query.filter(SystemOwner.name == recipient_name).first()
    if owner and owner.entra_id and "@" in owner.entra_id:
        return owner.entra_id
    return "AD@sourcenext.com"


def _mail_log(msg: str) -> None:
    current_app.logger.warning(msg)
    try:
        log_path = Path("C:/inetpub/process_approval/mail_debug.log")
        with log_path.open("a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except Exception as exc:  # noqa: BLE001
        current_app.logger.error("[mail] log write failed: %s", exc)


def _slack_log(msg: str) -> None:
    current_app.logger.warning(msg)


def _slack_api_call(token: str, method: str, payload: dict) -> dict | None:
    api_base = (current_app.config.get("SLACK_API_BASE_URL") or "https://slack.com/api").rstrip("/")
    url = f"{api_base}/{method}"
    body = urlencode(payload).encode("utf-8")
    req = Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        _slack_log(f"[slack] api call failed ({method}): {exc}")
        return None


def _send_slack_dm(recipient_email: str, subject: str, body_lines: list[str]) -> bool:
    cfg = current_app.config
    if not cfg.get("SLACK_DM_ENABLED"):
        return False
    token = (cfg.get("SLACK_BOT_TOKEN") or "").strip()
    if not token:
        _slack_log("[slack] skip: SLACK_BOT_TOKEN not configured")
        return False
    if not recipient_email or "@" not in recipient_email:
        _slack_log(f"[slack] skip: invalid recipient email: {recipient_email}")
        return False

    lookup = _slack_api_call(token, "users.lookupByEmail", {"email": recipient_email})
    if not lookup or not lookup.get("ok"):
        _slack_log(f"[slack] users.lookupByEmail failed for {recipient_email}: {lookup}")
        return False
    user_id = ((lookup.get("user") or {}).get("id") or "").strip()
    if not user_id:
        _slack_log(f"[slack] user id not found for {recipient_email}")
        return False

    conv = _slack_api_call(token, "conversations.open", {"users": user_id})
    if not conv or not conv.get("ok"):
        _slack_log(f"[slack] conversations.open failed for {recipient_email}: {conv}")
        return False
    channel_id = ((conv.get("channel") or {}).get("id") or "").strip()
    if not channel_id:
        _slack_log(f"[slack] channel id not found for {recipient_email}")
        return False

    text_lines = [subject, ""]
    text_lines.extend(body_lines[-8:])
    msg = _slack_api_call(
        token,
        "chat.postMessage",
        {"channel": channel_id, "text": "\n".join(text_lines)},
    )
    if not msg or not msg.get("ok"):
        _slack_log(f"[slack] chat.postMessage failed for {recipient_email}: {msg}")
        return False
    _slack_log(f"[slack] dm sent to {recipient_email}")
    return True


def _build_next_approver_slack_text(
    application: Application,
    next_name: str,
    subject: str,
) -> str:
    project_name = (
        application.project.name
        if application.project and application.project.name
        else application.project.code
        if application.project
        else "-"
    )
    lines = [
        subject,
        "",
        f"{next_name} 様",
        "",
        "承認依頼の書類があります。",
        "",
        f"[申請ID] {application.request_id}",
        f"[申請者] {application.applicant or '-'}",
        f"[プロジェクト名] {project_name}",
        f"[申請種別] {application.app_type or '-'}",
        "",
        "ログインして書類を確認してください。",
        _detail_url(),
    ]
    return "\n".join(lines)


def _detail_url() -> str:
    base_url = current_app.config.get("APP_BASE_URL", "").rstrip("/")
    pending_path = url_for("approvals.pending")
    if not base_url:
        return pending_path
    parsed = urlparse(base_url)
    base_path = (parsed.path or "").rstrip("/")
    trimmed_path = pending_path
    if base_path and pending_path.startswith(base_path):
        trimmed_path = pending_path[len(base_path) :] or "/"
        if not trimmed_path.startswith("/"):
            trimmed_path = f"/{trimmed_path}"
    return f"{base_url}{trimmed_path}"


def _base_body_header(title: str) -> list[str]:
    return [
        "========================================",
        f"    -- SD-PASS {title} --",
        "========================================",
    ]


def _dispatch_notification(
    app,
    notification_id: str,
    recipient: str,
    subject: str,
    body_lines: list[str],
    enable_mail: bool,
    enable_slack_dm: bool,
) -> None:
    with app.app_context():
        body = "\n".join(body_lines)
        if enable_mail:
            cfg = current_app.config
            server = (cfg.get("MAIL_SERVER") or "").strip()
            port = cfg.get("MAIL_PORT", "25")
            print(f"[mail] start notify {recipient}: {subject}", flush=True)
            _mail_log(f"[mail] start notify {recipient}: {subject}")
            print(f"[mail] sending to {recipient} via {server}:{port}", flush=True)
            _mail_log(f"[mail] sending to {recipient} via {server}:{port}")
            ok = send_mail(recipient, subject, body)
            print(f"[mail] send result: {ok}", flush=True)
            _mail_log(f"[mail] send result: {ok}")
        else:
            _mail_log("[mail] skip: MAIL_SERVER not configured")

        if enable_slack_dm:
            _send_slack_dm(recipient, subject, body_lines)


def send_application_notification(
    application: Application,
    recipient_name: str,
    subject: str,
    body_lines: list[str],
    *,
    email_notify: bool = True,
    slack_dm: bool = False,
) -> bool:
    cfg = current_app.config
    server = (cfg.get("MAIL_SERVER") or "").strip()
    if (email_notify and not server) and not slack_dm:
        _mail_log("[mail] skip: MAIL_SERVER not configured")
        return False

    try:
        recipient = _resolve_email(recipient_name)
    except Exception:  # noqa: BLE001
        current_app.logger.exception("[mail] resolve email failed for %s", recipient_name)
        _mail_log(f"[mail] resolve email failed for {recipient_name}")
        return False

    if not recipient:
        _mail_log(f"[mail] skip: no recipient resolved for {recipient_name}")
        return False

    app = current_app._get_current_object()
    try:
        _executor.submit(
            _dispatch_notification,
            app,
            application.request_id,
            recipient,
            subject,
            body_lines,
            email_notify and bool(server),
            slack_dm,
        )
    except RuntimeError as exc:
        current_app.logger.error("[mail] notification executor unavailable: %s", exc)
        return False
    return True


def notify_next_approver(application: Application, next_name: str) -> bool:
    subject = "【SD-PASS】承認依頼メール"
    project_name = (
        application.project.name
        if application.project and application.project.name
        else application.project.code
        if application.project
        else "-"
    )
    detail_url = _detail_url()
    body_lines = [
        *_base_body_header("承認依頼メール"),
        f"{next_name} 様",
        "",
        "承認依頼の書類があります。",
        "",
        f"[申請ID] {application.request_id}",
        f"[申請者] {application.applicant or '-'}",
        f"[プロジェクト名] {project_name}",
        f"[申請種別] {application.app_type or '-'}",
        "[コメント]",
        "",
        "ログインして書類を確認してください。",
        detail_url,
    ]
    return send_application_notification(
        application,
        next_name,
        subject,
        email_notify=True,
        slack_dm=True,
        body_lines=body_lines,
    )


def notify_next_approver_slack_only(application: Application, next_name: str) -> bool:
    subject = "【SD-PASS】承認依頼メール"
    slack_text = _build_next_approver_slack_text(application, next_name, subject)
    return _send_slack_dm(_resolve_email(next_name) or "", subject, [slack_text])


def _format_comment(comment: str | None) -> str:
    text = (comment or "").strip()
    return text if text else "-"


def _notify_applicant_status_change(
    application: Application,
    comment: str | None,
    status_label: str,
    title: str,
    description: str,
) -> bool:
    applicant = application.applicant or ""
    subject = f"【SD-PASS】{title}"
    project_name = (
        application.project.name
        if application.project and application.project.name
        else application.project.code
        if application.project
        else "-"
    )
    body_lines = [
        *_base_body_header(title),
        f"{applicant} 様",
        "",
        f"[申請ID] {application.request_id}",
        f"[申請者] {applicant or '-'}",
        f"[プロジェクト名] {project_name}",
        f"[申請種別] {application.app_type or '-'}",
        "",
        f"現在のステータス: {status_label}",
        "",
        description,
        "",
        f"[コメント] {_format_comment(comment)}",
        "",
        "ログインして書類を確認してください。",
        _detail_url(),
    ]
    return send_application_notification(application, applicant, subject, body_lines)


def notify_applicant_remand(application: Application, comment: str) -> bool:
    return _notify_applicant_status_change(
        application,
        comment,
        "差戻し",
        "差戻し通知",
        "申請が差戻しされました。",
    )


def notify_applicant_reject(application: Application, comment: str) -> bool:
    return _notify_applicant_status_change(
        application,
        comment,
        "却下",
        "却下通知",
        "申請が却下されました。",
    )

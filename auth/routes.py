from __future__ import annotations

import uuid
from urllib.parse import urljoin, urlparse

from flask import (
    abort,
    current_app,
    redirect,
    request,
    session,
    url_for,
)

from . import bp
import json

from .msal_client import SCOPES, build_auth_url, build_msal_app
from models import SystemOwner

STATE_SESSION_KEY = "auth_state"
POST_LOGIN_REDIRECT_KEY = "post_login_redirect"


def _is_safe_redirect(target: str) -> bool:
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return (
        test_url.scheme in ("http", "https")
        and ref_url.netloc == test_url.netloc
    )


@bp.route("/signin")
def signin():
    next_url = request.args.get("next")
    if next_url and _is_safe_redirect(next_url):
        session[POST_LOGIN_REDIRECT_KEY] = next_url

    state = uuid.uuid4().hex
    session[STATE_SESSION_KEY] = state

    try:
        authorization_url = build_auth_url(state)
    except RuntimeError as exc:
        abort(500, description=str(exc))

    return redirect(authorization_url)


@bp.route("/callback")
def callback():
    error = request.args.get("error")
    if error:
        description = request.args.get("error_description", error)
        abort(401, description=description)

    state = request.args.get("state")
    if not state or state != session.get(STATE_SESSION_KEY):
        abort(401, description="認証状態が不正です。再度サインインしてください。")

    code = request.args.get("code")
    if not code:
        abort(400, description="認証コードが受信できませんでした。")

    settings = current_app.config
    try:
        msal_app = build_msal_app()
        result = msal_app.acquire_token_by_authorization_code(
            code,
            scopes=SCOPES,
            redirect_uri=settings["AZURE_REDIRECT_URI"],
        )
    except RuntimeError as exc:
        abort(500, description=str(exc))

    if not result or "error" in result:
        description = result.get("error_description") if isinstance(result, dict) else "トークン取得に失敗しました。"
        abort(401, description=description)

    claims = result.get("id_token_claims") or {}
    email = claims.get("preferred_username") or ""
    entra_id = ""
    if email and "@" in email:
        entra_id = email.split("@", 1)[0].lower()
    owner = SystemOwner.query.filter(SystemOwner.entra_id == entra_id).first() if entra_id else None

    session["user"] = {
        "name": claims.get("name"),
        "email": email,
        "entra_id": entra_id,
        "oid": claims.get("oid"),
        "is_admin": bool(owner.is_admin) if owner else False,
    }
    session.pop(STATE_SESSION_KEY, None)

    redirect_target = session.pop(POST_LOGIN_REDIRECT_KEY, None)
    if not redirect_target or not _is_safe_redirect(redirect_target):
        redirect_target = url_for("core.home")

    return redirect(redirect_target)


@bp.route("/signout")
def signout():
    session.clear()
    tenant_id = current_app.config.get("AZURE_TENANT_ID")
    post_logout = url_for("core.home", _external=True)
    if tenant_id:
        return redirect(
            f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/logout"
            f"?post_logout_redirect_uri={post_logout}"
        )
    return redirect(post_logout)

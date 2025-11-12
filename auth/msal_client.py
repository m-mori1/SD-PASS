from __future__ import annotations

import msal
from flask import current_app


SCOPES = ["User.Read"]


def _get_required_config() -> dict:
    cfg = current_app.config
    required = [
        "AZURE_TENANT_ID",
        "AZURE_CLIENT_ID",
        "AZURE_CLIENT_SECRET",
        "AZURE_REDIRECT_URI",
    ]
    missing = [key for key in required if not cfg.get(key)]
    if missing:
        missing_keys = ", ".join(missing)
        raise RuntimeError(
            f"Azure Entra ID の設定が不足しています: {missing_keys}。"
            "config.py と .env を確認してください。"
        )
    return {key: cfg[key] for key in required}


def _authority(tenant_id: str) -> str:
    return f"https://login.microsoftonline.com/{tenant_id}"


def build_msal_app(token_cache=None) -> msal.ConfidentialClientApplication:
    settings = _get_required_config()
    return msal.ConfidentialClientApplication(
        settings["AZURE_CLIENT_ID"],
        authority=_authority(settings["AZURE_TENANT_ID"]),
        client_credential=settings["AZURE_CLIENT_SECRET"],
        token_cache=token_cache,
    )


def build_auth_url(state: str) -> str:
    settings = _get_required_config()
    app = build_msal_app()
    return app.get_authorization_request_url(
        scopes=SCOPES,
        state=state,
        redirect_uri=settings["AZURE_REDIRECT_URI"],
    )

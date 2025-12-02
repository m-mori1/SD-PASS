from functools import wraps
from typing import Iterable
from urllib.parse import urlparse, urljoin

from flask import abort, request, redirect, session, url_for


def _is_safe_redirect(target: str) -> bool:
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return (
        test_url.scheme in ("http", "https")
        and ref_url.netloc == test_url.netloc
    )


def login_required(view):
    """Require an authenticated session before executing the view."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("user"):
            return view(*args, **kwargs)

        next_url = request.url
        if not _is_safe_redirect(next_url):
            next_url = url_for("core.home")

        return redirect(url_for("auth.signin", next=next_url))

    return wrapped


def user_has_role(role: str) -> bool:
    if not role:
        return False
    user = session.get("user") or {}
    normalized = role.strip().lower()
    if normalized == "admin":
        return bool(user.get("is_admin"))
    if normalized == "approver":
        return bool(user.get("is_admin") or user.get("is_approver"))
    if normalized == "system_owner":
        return bool(user.get("is_system_owner") or user.get("is_admin"))
    if normalized == "applicant":
        return bool(user)
    return False


def user_has_any_role(roles: Iterable[str]) -> bool:
    return any(user_has_role(role) for role in roles)


def roles_required(*roles: str):
    """Abort with 403 if the current user does not have one of the required roles.

    Assumes the view is already protected by `login_required`.
    """

    allowed_roles = tuple(role for role in roles if role)

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not allowed_roles or user_has_any_role(allowed_roles):
                return view(*args, **kwargs)
            abort(403)

        return wrapped

    return decorator

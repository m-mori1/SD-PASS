from functools import wraps
from urllib.parse import urlparse, urljoin

from flask import request, redirect, session, url_for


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

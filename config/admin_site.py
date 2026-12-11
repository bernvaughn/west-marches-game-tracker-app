"""Wrap the Django admin login view with rate limiting."""

from django.conf import settings

from accounts.ratelimit import rate_limit


def rate_limit_admin_login(site) -> None:
    """Wrap ``site.login`` with the existing ``rate_limit`` decorator.

    Uses the ``admin_login`` prefix, keys on client IP, counts POST only,
    and applies ``RATELIMIT_LOGIN_*`` values. Guarded by a marker attribute
    so a urlconf reload does not wrap twice.
    """
    if getattr(site, "_ratelimit_admin_login_wrapped", False):
        return

    site.login = rate_limit(
        prefix="admin_login",
        limit=lambda: settings.RATELIMIT_LOGIN_ATTEMPTS,
        window=lambda: settings.RATELIMIT_LOGIN_WINDOW,
        count_methods=("POST",),
        html_429=True,
    )(site.login)
    site._ratelimit_admin_login_wrapped = True

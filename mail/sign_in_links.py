"""Send a fresh sign-in link to an account that never set a password."""

from django.shortcuts import render
from django.urls import reverse

from accounts.ratelimit import check_rate_limit, client_limit_key, get_rate_limit_key
from mail.builders import render_email, subject_line
from mail.service import email_enabled, queue_email
from mail.suppression import is_suppressed
from mail.tokens import issue, revoke_all, revoke_older
from sandbox.conf import demo_mode

NO_EMAIL_MESSAGE = "Email is not available. Ask a club admin for a new temporary password."

NEW_LINK_MESSAGE = (
    "If an account can use this link, we have emailed a new sign-in link. "
    "The new link works for 7 days."
)


def send_sign_in_link(request, user, club=None):
    """Replace every unused welcome link of the user and email a new 7-day link."""
    revoke_all("welcome", user)
    raw_token = issue("welcome", user, club=club)
    welcome_link = request.build_absolute_uri(
        reverse("mail_public:welcome_set_password", args=[raw_token])
    )
    subject, text, html = render_email(
        "welcome",
        "sign_in_link",
        {
            "subject": subject_line(None, "your new sign-in link"),
            "user": user,
            "club": None,
            "welcome_link": welcome_link,
        },
        None,
    )
    return queue_email(
        kind="welcome",
        to=user.email,
        club=None,
        subject=subject,
        text=text,
        html=html,
        user=user,
    )


def send_password_reset_link(request, user) -> bool:
    """Replace unused reset links of the user and email a new 1-hour link.

    Returns False when email is not available for the user's address.
    """
    if email_unavailable(user.email):
        return False
    revoke_older("password_reset", user)
    raw_token = issue("password_reset", user)
    reset_link = request.build_absolute_uri(f"/mail/reset/{raw_token}/")
    subject, text, html = render_email(
        "password_reset",
        "password_reset",
        {
            "subject": subject_line(None, "reset your password"),
            "user": user,
            "club": None,
            "reset_link": reset_link,
        },
        None,
    )
    queue_email(
        kind="password_reset",
        to=user.email,
        club=None,
        subject=subject,
        text=text,
        html=html,
        user=user,
    )
    return True


def site_email_off() -> bool:
    """True when email is off for the site or in demo mode."""
    return not email_enabled() or demo_mode()


def email_unavailable(address) -> bool:
    """True when email is off, in demo mode, or the address is suppressed."""
    return site_email_off() or bool(address and is_suppressed(address))


def rate_limited_response(request, address, template, extra_ctx=None):
    """Apply the visitor (10/hour) and address (3/hour) limits.

    Returns a 429 response, or None when the request may go on.
    """
    visitor_key = get_rate_limit_key("forgot_password_visitor", client_limit_key(request), 3600)
    allowed, _remaining, retry_after = check_rate_limit(visitor_key, 10, 3600)
    if allowed:
        address_key = get_rate_limit_key("forgot_password_address", address, 3600)
        allowed, _remaining, retry_after = check_rate_limit(address_key, 3, 3600)
        error = "Too many requests for this address. Please try again later."
    else:
        error = "Too many requests. Please try again later."
    if allowed:
        return None
    ctx = {**(extra_ctx or {}), "error": error, "retry_after": retry_after}
    return render(request, template, ctx, status=429)

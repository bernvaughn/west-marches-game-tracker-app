"""Forgot password and password reset views."""

from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils.cache import add_never_cache_headers
from django.views.decorators.http import require_http_methods

from accounts.passwords import (
    check_password_rules,
    password_rules,
    rules_failed_message,
    save_password_history,
)
from accounts.signals import EMAIL_RESET, send_password_set
from accounts.views.core import after_sign_in_url, set_known_device
from mail.sessions import end_all_sessions
from mail.sign_in_links import (
    NO_EMAIL_MESSAGE,
    rate_limited_response,
    send_password_reset_link,
    send_sign_in_link,
    site_email_off,
)
from mail.tokens import consume, peek

User = get_user_model()


NEUTRAL_MESSAGE = (
    "If an account exists for that address, we have emailed it a link. "
    "A password reset link works for 1 hour. "
    "A link to set a first password works for 7 days. "
    "No email after a few minutes? Ask a club admin for a temporary password."
)


@require_http_methods(["GET", "POST"])
def forgot_password(request):
    """Public view: GET shows email form, POST sends reset or sign-in link."""
    if request.method == "GET":
        return render(request, "mail/forgot_password.html")

    # POST - process the email
    email = request.POST.get("email", "").strip().lower()

    limited = rate_limited_response(request, email, "mail/forgot_password.html")
    if limited is not None:
        return limited

    # Only the site-wide switch changes the answer. A suppressed address stays neutral.
    if site_email_off():
        return render(request, "mail/forgot_password.html", {"error": NO_EMAIL_MESSAGE})

    # Look up user case-insensitively
    user = User.objects.filter(email__iexact=email).first()

    if user is not None and user.must_change_password:
        send_sign_in_link(request, user)
    elif user is not None:
        send_password_reset_link(request, user)

    # Always render the same neutral answer
    return render(
        request,
        "mail/forgot_password.html",
        {"success": NEUTRAL_MESSAGE},
    )


@require_http_methods(["GET", "POST"])
def reset_password(request, token):
    """Public view: GET shows password form, POST resets password and consumes token."""
    # Peek at the token first (GET doesn't consume)
    peeked = peek(token, "password_reset")
    if peeked is None:
        ctx = {"valid": False, "expired": True}
        response = render(request, "mail/reset_password.html", ctx)
        add_never_cache_headers(response)
        return response

    if request.method == "GET":
        ctx = {
            "valid": True,
            "rules": password_rules(user=peeked.user)[0],
            "token": token,
        }
        response = render(request, "mail/reset_password.html", ctx)
        add_never_cache_headers(response)
        return response

    # POST - validate and reset password
    password = request.POST.get("password", "")
    confirm = request.POST.get("confirm", "")

    # Check the rules on every submit, so one try reports every problem.
    rules, other_messages, rules_failed = check_password_rules(password, peeked.user)
    problems = []
    if rules_failed or other_messages:
        problems.append(rules_failed_message(other_messages))
    if password != confirm:
        problems.append("Passwords do not match.")
    if problems:
        ctx = {
            "valid": True,
            "rules": rules,
            "token": token,
            "error": " ".join(problems),
        }
        response = render(request, "mail/reset_password.html", ctx)
        add_never_cache_headers(response)
        return response

    # Try to consume the token
    consumed = consume(token, "password_reset")
    if consumed is None:
        ctx = {
            "valid": False,
            "error": "This link has already been used or has expired.",
        }
        response = render(request, "mail/reset_password.html", ctx)
        add_never_cache_headers(response)
        return response

    # Set the password
    with transaction.atomic():
        user = consumed.user
        user.set_password(password)
        user.must_change_password = False
        # Skip the password change notice email (handled by post_save hook)
        user._mail_skip_password_notice = True
        user.save(update_fields=["password", "must_change_password"])
        save_password_history(user, password)

    send_password_set(user, EMAIL_RESET)

    # Sign out all other sessions for this user
    end_all_sessions(user)

    if not user.is_active:
        messages.info(
            request,
            "Your password has been reset, but this account is deactivated. "
            "Ask a club admin for help.",
        )
        return redirect("login")

    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    messages.success(request, "Your password has been reset. You are signed in.")
    response = redirect(after_sign_in_url(user))
    set_known_device(request, response, user)
    return response

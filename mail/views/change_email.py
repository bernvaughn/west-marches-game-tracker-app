"""Views for changing email address (E9)."""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.db import transaction
from django.shortcuts import render
from django.views import View

from accounts.permissions import club_member_required
from accounts.ratelimit import rate_limit
from mail.builders_email_change import (
    build_confirm_email,
    build_email_changed_notice,
)
from mail.forms import ChangeEmailForm
from mail.service import email_enabled, queue_email
from mail.sessions import end_all_sessions
from mail.tokens import consume, issue, peek, revoke_all

CHANGE_EMAIL_SENT = "If that address is free, we sent a confirmation link to it."


@club_member_required
@rate_limit(
    prefix="email_change",
    limit=lambda: settings.RATELIMIT_EMAIL_CHANGE_ATTEMPTS,
    window=lambda: settings.RATELIMIT_EMAIL_CHANGE_WINDOW,
    key_func=lambda req, club_slug: str(req.user.id),
    count_methods=("POST",),
    html_429=True,
)
def change_email(request, club_slug):
    """Club view to request an email change.

    GET: Shows form with current email.
    POST: Validates new email, issues token, queues confirmation email to new address.
    """
    club = request.club
    user = request.user
    current_email = user.email

    if request.method == "GET":
        form = ChangeEmailForm(user=user)
        return render(
            request,
            "mail/change_email.html",
            {"club": club, "current_email": current_email, "form": form},
        )

    # POST: process new email
    form = ChangeEmailForm(request.POST, user=user)
    if not form.is_valid():
        return render(
            request,
            "mail/change_email.html",
            {"club": club, "current_email": current_email, "form": form},
            status=400,
        )

    new_email = form.cleaned_data["new_email"].strip().lower()

    # Validation
    error = None
    if new_email == current_email.lower():
        error = "This is already your email address."

    # Check if email is already used by another account (case-insensitive)
    if not error:
        from accounts.models import User

        existing_user = User.objects.filter(email__iexact=new_email).exclude(pk=user.pk).first()
        if existing_user:
            # Neutral answer - same as E4 (forgot password)
            # Show success but send nothing
            messages.success(
                request,
                CHANGE_EMAIL_SENT,
            )
            form = ChangeEmailForm(user=user)  # Reset form for neutral answer
            return render(
                request,
                "mail/change_email.html",
                {"club": club, "current_email": current_email, "form": form},
            )

    if error:
        form.add_error("new_email", error)
        return render(
            request,
            "mail/change_email.html",
            {"club": club, "current_email": current_email, "form": form},
            status=400,
        )

    # Check if email is enabled - if not, show neutral answer
    if not email_enabled():
        messages.success(
            request,
            CHANGE_EMAIL_SENT,
        )
        return render(
            request,
            "mail/change_email.html",
            {"club": club, "current_email": current_email, "form": ChangeEmailForm(user=user)},
        )

    # Issue email_change token (24 hours TTL)
    raw_token = issue(
        purpose="email_change",
        user=user,
        club=club,
        extra={"new_email": new_email, "old_email": current_email},
    )

    # Build confirm URL
    from django.urls import reverse

    confirm_url = request.build_absolute_uri(reverse("mail_public:confirm_email", args=[raw_token]))

    # Queue confirmation email to NEW address
    subject, text, html = build_confirm_email(
        {
            "user": user,
            "club": club,
            "new_email": new_email,
            "old_email": current_email,
            "confirm_url": confirm_url,
            "site_url": request.build_absolute_uri("/").rstrip("/"),
        }
    )

    result = queue_email(
        kind="email_change",
        to=new_email,
        club=club,
        subject=subject,
        text=text,
        html=html,
        user=user,
    )

    if result.status == "refused":
        # Address is suppressed - neutral answer
        messages.success(
            request,
            CHANGE_EMAIL_SENT,
        )
    elif result.status == "failed":
        # Email is off for this site - neutral answer
        messages.success(
            request,
            CHANGE_EMAIL_SENT,
        )
    else:
        messages.success(request, CHANGE_EMAIL_SENT)

    return render(
        request,
        "mail/change_email.html",
        {"club": club, "current_email": current_email, "form": ChangeEmailForm(user=user)},
    )


class ConfirmEmailView(View):
    """Public view to confirm email change via token.

    GET: Shows confirmation page with new email address.
    POST: Consumes token, changes user's email, sends notice to old address.
    """

    template_name = "mail/confirm_email.html"

    def get(self, request, token):
        """Show confirmation page. Does not consume the token."""
        ot_token = peek(token, "email_change")
        if not ot_token:
            return render(request, self.template_name, {"error": "invalid_or_expired"})

        extra = ot_token.extra or {}
        new_email = extra.get("new_email")
        old_email = extra.get("old_email")

        if not new_email or not old_email:
            return render(request, self.template_name, {"error": "invalid_token_data"})

        # Check if signed-in user differs from token user
        if request.user.is_authenticated and request.user != ot_token.user:
            return render(request, self.template_name, {"error": "not_for_you"})

        context = {
            "token": token,
            "new_email": new_email,
            "old_email": old_email,
            "club": ot_token.club,
            "show_form": True,
        }
        return render(request, self.template_name, context)

    def post(self, request, token):
        """Confirm email change. Consumes token and changes email."""
        ot_token = peek(token, "email_change")
        if not ot_token:
            return render(request, self.template_name, {"error": "invalid_or_expired"})

        if request.user.is_authenticated and request.user != ot_token.user:
            return render(request, self.template_name, {"error": "not_for_you"})

        ot_token = consume(token, "email_change")
        if not ot_token:
            return render(request, self.template_name, {"error": "invalid_or_expired"})

        extra = ot_token.extra or {}
        new_email = extra.get("new_email")
        old_email = extra.get("old_email")

        if not new_email or not old_email:
            return render(request, self.template_name, {"error": "invalid_token_data"})

        user = ot_token.user
        club = ot_token.club

        # Check if new_email is already used by another account (case-insensitive)
        from accounts.models import User

        existing_user = User.objects.filter(email__iexact=new_email).exclude(pk=user.pk).first()
        if existing_user:
            # Neutral answer - show success but don't change anything
            return render(
                request,
                self.template_name,
                {
                    "error": None,
                    "neutral": True,
                    "message": "If that email address is not already in use, it has been updated.",
                },
            )

        # Change the user's email (which is also their sign-in name). Normalize
        # so the stored email is always lower-cased, matching every other write
        # path and making login case-insensitive.
        with transaction.atomic():
            user.email = new_email.strip().lower()
            user.save(update_fields=["email"])

            # Sign out every session, also this one.
            revoke_all("password_reset", user)
            end_all_sessions(user)
            logout(request)

        # Send "email changed" notice to OLD address
        subject, text, html = build_email_changed_notice(
            {
                "user": user,
                "club": club,
                "old_email": old_email,
                "new_email": new_email,
                "site_url": request.build_absolute_uri("/").rstrip("/"),
            }
        )

        queue_email(
            kind="email_change",
            to=old_email,
            club=club,
            subject=subject,
            text=text,
            html=html,
            user=user,
        )

        # Success - show confirmation page
        context = {
            "error": None,
            "confirmed": True,
            "new_email": new_email,
            "club": club,
            "message": (
                "Your email address has been changed. "
                "You can now sign in with your new email address."
            ),
        }
        return render(request, self.template_name, context)

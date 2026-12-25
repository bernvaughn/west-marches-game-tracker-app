"""Contact email view for club settings."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.permissions import club_admin_required
from mail.models import ClubMailSettings
from mail.service import email_disabled_reason, email_enabled

BLANK_ERROR = "Enter an email, or use Remove."


def _settings_redirect(club, query=""):
    return redirect(reverse("accounts:club_settings", args=[club.slug]) + query + "#email")


@club_admin_required
def contact_email(request, club_slug):
    """Update or remove the club's contact email (club admin only)."""
    club = request.club
    mail_settings, _ = ClubMailSettings.objects.get_or_create(club=club)
    htmx = bool(request.headers.get("HX-Request"))

    context = {
        "club": club,
        "settings": mail_settings,
        "saved": False,
        "email_on": email_enabled(),
        "disabled_reason": email_disabled_reason(),
    }
    template = "mail/_club_contact_card.html"

    if request.method != "POST":
        return render(request, template, context)

    action = request.POST.get("action", "save")

    if action == "remove":
        if not htmx and request.POST.get("confirmed") != "yes":
            return _settings_redirect(club, "?remove_contact=1")
        mail_settings.contact_email = ""
        mail_settings.save(update_fields=["contact_email"])
        if not htmx:
            messages.success(request, "Contact email removed.")
            return _settings_redirect(club)
        context.update(saved=True, saved_title="Contact email removed.")
        return render(request, template, context)

    email = request.POST.get("contact_email", "").strip().lower()
    error = ""
    if not email:
        error = BLANK_ERROR
    else:
        try:
            validate_email(email)
        except ValidationError:
            error = "Enter a valid email address."
    if error:
        if not htmx:
            messages.error(request, error)
            return _settings_redirect(club)
        context["error"] = error
        return render(request, template, context, status=400)

    mail_settings.contact_email = email
    mail_settings.save(update_fields=["contact_email"])
    if not htmx:
        messages.success(request, "Contact email saved.")
        return _settings_redirect(club)
    context.update(saved=True, saved_title="Contact email saved.")
    return render(request, template, context)

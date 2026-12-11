"""Views for club settings."""

from django.contrib import messages
from django.shortcuts import redirect, render

from items.models import ClubWeightSettings

from ..forms.club_settings import ClubSettingsForm, ClubWeightSettingsForm
from ..permissions import club_admin_required


@club_admin_required
def club_settings(request, club_slug):
    """Allow club admins to edit the club's time zone and weight settings."""
    club = request.club
    weight_settings, _ = ClubWeightSettings.objects.get_or_create(club=club)

    if request.method == "POST":
        form_key = request.POST.get("form")
        if form_key == "weight" or "count_coin_weight" in request.POST:
            # Weight tracking card ("Save weight settings"). An unchecked
            # checkbox sends no field, so POST alone cannot identify the
            # card; the hidden "form" marker does. "count_coin_weight" is
            # the fallback for old clients that do not send the marker.
            form = ClubSettingsForm(instance=club)
            weight_form = ClubWeightSettingsForm(request.POST, instance=weight_settings)
            if weight_form.is_valid():
                weight_form.save()
                messages.success(request, "Weight settings saved.")
                return redirect("accounts:club_settings", club_slug=club.slug)
        elif form_key == "timezone" or "timezone" in request.POST:
            # Time zone card ("Save time zone") — the default branch for any
            # other card POST.
            form = ClubSettingsForm(request.POST, instance=club)
            weight_form = ClubWeightSettingsForm(instance=weight_settings)
            if form.is_valid():
                club.timezone = form.cleaned_data["timezone"]
                club.save(update_fields=["timezone"])
                messages.success(request, "Time zone saved.")
                return redirect("accounts:club_settings", club_slug=club.slug)
        else:
            # No recognised card marker: re-render without saving. Both
            # context vars stay bound so rendering never raises.
            form = ClubSettingsForm(instance=club)
            weight_form = ClubWeightSettingsForm(instance=weight_settings)
    else:
        form = ClubSettingsForm(instance=club)
        weight_form = ClubWeightSettingsForm(instance=weight_settings)

    # The embedded mail cards (contact email, test email) need this context on a
    # plain page load, not just after their own HTMX actions.
    from mail.models import ClubMailSettings, EmailMessage
    from mail.service import (
        email_can_send,
        email_disabled_reason,
        email_enabled,
        test_email_unavailable_reason,
    )

    from ..models import Membership

    context = {
        "club": club,
        "form": form,
        "weight_form": weight_form,
        "settings": ClubMailSettings.objects.get_or_create(club=club)[0],
        "admins": Membership.objects.filter(club=club, is_club_admin=True).select_related("user"),
        "email_on": email_enabled(),
        "can_send": email_can_send(),
        "disabled_reason": email_disabled_reason(),
        "send_blocked_reason": test_email_unavailable_reason(),
        "recent_tests": EmailMessage.objects.filter(club=club, kind="test").order_by("-created")[
            :10
        ],
    }
    return render(request, "accounts/clubs/settings.html", context)

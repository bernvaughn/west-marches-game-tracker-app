"""Views for club settings."""

from django.contrib import messages
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from django.urls import reverse

from items.models import ClubWeightSettings

from ..features import feature_enabled, set_feature
from ..features_open_work import open_work_for
from ..forms.club_settings import (
    ClubSettingsForm,
    ClubWeightSettingsForm,
    FeaturesForm,
    PetSettingsForm,
    RulesEditionForm,
    StartingLevelForm,
)
from ..permissions import club_admin_required


@club_admin_required
def club_settings(request, club_slug):
    """Allow club admins to edit the club's time zone, weight, and feature settings."""
    club = request.club
    weight_settings, _ = ClubWeightSettings.objects.get_or_create(club=club)

    if request.method == "POST":
        form_key = request.POST.get("form")
        if form_key == "features":
            # Features card ("Save features").
            form = ClubSettingsForm(instance=club)
            weight_form = ClubWeightSettingsForm(instance=weight_settings)
            features_form_bound = FeaturesForm(club, request.POST)

            if features_form_bound.is_valid():
                turn_on, turn_off = features_form_bound.changes()

                if turn_off and not request.POST.get("confirm"):
                    # Turning off at least one feature without confirm: show confirm step.
                    # Do NOT save anything yet.
                    confirm_context = {key: open_work_for(club, [key])[key] for key in turn_off}
                    # Pass both bound form (for posted values) and unbound form (for current state)
                    features_form_unbound = FeaturesForm(club)
                    context = _build_context(
                        club,
                        form,
                        weight_form,
                        features_form_unbound,
                        features_confirm=confirm_context,
                        features_form_posted=features_form_bound,
                    )
                    return render(request, "accounts/clubs/settings.html", context)

                # Either no features turning off, or confirm=1 posted: save changes.
                for key in turn_on:
                    set_feature(club, key, True)
                for key in turn_off:
                    set_feature(club, key, False)

                # Build a human-readable summary of what changed.
                changed_labels = []
                for key in turn_on:
                    changed_labels.append(f"{_feature_label(key)} on")
                for key in turn_off:
                    changed_labels.append(f"{_feature_label(key)} off")

                if changed_labels:
                    messages.success(request, f"Features saved: {', '.join(changed_labels)}.")
                else:
                    messages.info(request, "No feature changes.")

                return redirect("accounts:club_settings", club_slug=club.slug)
            else:
                # Invalid features form: re-render with errors
                features_form_unbound = FeaturesForm(club)
                context = _build_context(
                    club,
                    form,
                    weight_form,
                    features_form_unbound,
                )
                return render(request, "accounts/clubs/settings.html", context)

        elif form_key == "weight" or "count_coin_weight" in request.POST:
            # Weight tracking card ("Save weight settings"). An unchecked
            # checkbox sends no field, so POST alone cannot identify the
            # card; the hidden "form" marker does. "count_coin_weight" is
            # the fallback for old clients that do not send the marker.
            form = ClubSettingsForm(instance=club)
            weight_form = ClubWeightSettingsForm(request.POST, instance=weight_settings)
            features_form_unbound = FeaturesForm(club)  # unbound
            if weight_form.is_valid():
                weight_form.save()
                messages.success(request, "Weight settings saved.")
                return redirect("accounts:club_settings", club_slug=club.slug)
        elif form_key == "pets":
            # Pets card ("Save pets setting"). Refused when the pets feature
            # is off: the section is hidden, so no honest client posts it.
            if not feature_enabled(club, "pets"):
                return HttpResponseForbidden()
            pets_form = PetSettingsForm(request.POST, instance=club)
            if pets_form.is_valid():
                club = pets_form.save(commit=False)
                club.save(update_fields=["pet_sale_percent"])
                percent = pets_form.cleaned_data["pet_sale_percent"]
                messages.success(
                    request, f"Pet sale percentage saved: pets sell for {percent}% of their value."
                )
                return redirect("accounts:club_settings", club_slug=club.slug)
            # Invalid: re-render with the bound form. The other forms stay
            # unbound so the other cards keep their current values.
            form = ClubSettingsForm(instance=club)
            weight_form = ClubWeightSettingsForm(instance=weight_settings)
            features_form_unbound = FeaturesForm(club)
            context = _build_context(
                club, form, weight_form, features_form_unbound, pets_form=pets_form
            )
            return render(request, "accounts/clubs/settings.html", context)
        elif form_key == "rules_edition":
            # Rules edition card. Writes only Club.rules_edition.
            rules_form = RulesEditionForm(request.POST, instance=club)
            if rules_form.is_valid():
                club = rules_form.save(commit=False)
                club.save(update_fields=["rules_edition"])
                messages.success(
                    request, f"Rules edition saved: {club.get_rules_edition_display()}."
                )
                return redirect(
                    f"{reverse('accounts:club_settings', args=[club.slug])}#rules-edition"
                )
            form = ClubSettingsForm(instance=club)
            weight_form = ClubWeightSettingsForm(instance=weight_settings)
            features_form_unbound = FeaturesForm(club)
            context = _build_context(
                club, form, weight_form, features_form_unbound, rules_form=rules_form
            )
            return render(request, "accounts/clubs/settings.html", context)
        elif form_key == "starting_level":
            # Starting level card. Writes only the two starting-level fields.
            level_form = StartingLevelForm(request.POST, instance=club)
            if level_form.is_valid():
                club = level_form.save(commit=False)
                club.save(update_fields=["starting_level", "require_starting_level"])
                verb = "must start" if club.require_starting_level else "start"
                messages.success(
                    request,
                    f"Starting level saved: new characters {verb} at level {club.starting_level}.",
                )
                return redirect(
                    f"{reverse('accounts:club_settings', args=[club.slug])}#starting-level"
                )
            form = ClubSettingsForm(instance=club)
            weight_form = ClubWeightSettingsForm(instance=weight_settings)
            features_form_unbound = FeaturesForm(club)
            context = _build_context(
                club, form, weight_form, features_form_unbound, starting_level_form=level_form
            )
            return render(request, "accounts/clubs/settings.html", context)
        elif form_key == "timezone" or "timezone" in request.POST:
            # Time zone card ("Save time zone") — the default branch for any
            # other card POST.
            form = ClubSettingsForm(request.POST, instance=club)
            weight_form = ClubWeightSettingsForm(instance=weight_settings)
            features_form_unbound = FeaturesForm(club)  # unbound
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
            features_form_unbound = FeaturesForm(club)  # unbound
    else:
        form = ClubSettingsForm(instance=club)
        weight_form = ClubWeightSettingsForm(instance=weight_settings)
        features_form_unbound = FeaturesForm(club)

    context = _build_context(club, form, weight_form, features_form_unbound)
    return render(request, "accounts/clubs/settings.html", context)


def _build_context(
    club,
    form,
    weight_form,
    features_form,
    features_confirm=None,
    features_form_posted=None,
    pets_form=None,
    rules_form=None,
    starting_level_form=None,
):
    """Build the template context for club settings."""
    from mail.models import ClubMailSettings, EmailMessage
    from mail.service import (
        email_can_send,
        email_disabled_reason,
        email_enabled,
        test_email_unavailable_reason,
    )

    from ..models import Membership

    if pets_form is None:
        pets_form = PetSettingsForm(instance=club)

    if rules_form is None:
        rules_form = RulesEditionForm(instance=club)

    if starting_level_form is None:
        starting_level_form = StartingLevelForm(instance=club)

    context = {
        "club": club,
        "starting_level_form": starting_level_form,
        "rules_form": rules_form,
        "form": form,
        "weight_form": weight_form,
        "features_form": features_form,
        "pets_form": pets_form,
        "show_pets": feature_enabled(club, "pets"),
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
    if features_confirm is not None:
        context["features_confirm"] = features_confirm
    if features_form_posted is not None:
        context["features_form_posted"] = features_form_posted
    return context


def _feature_label(key: str) -> str:
    """Return the human-readable label for a feature key."""
    from ..features import FEATURES_BY_KEY

    feature = FEATURES_BY_KEY.get(key)
    return feature.label if feature else key

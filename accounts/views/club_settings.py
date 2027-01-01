"""Views for club settings."""

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from character_build import hit_points
from character_build.ability_methods import METHOD_LABELS
from character_build.ability_scores import rules_for
from downtime.held_points import CHOOSABLE, held_summary, settle_held_points, turn_downtime_on
from downtime.models import ClearedHeldPoints
from items.models import ClubWeightSettings

from ..features import FEATURES, feature_enabled, feature_switch_on, set_feature
from ..features_open_work import open_work_for
from ..forms.club_settings import (
    AbilityRulesForm,
    ClubSettingsForm,
    ClubWeightSettingsForm,
    FeaturesForm,
    HitPointRuleForm,
    PetSettingsForm,
    RulesEditionForm,
    StartingLevelForm,
)
from ..models import Club
from ..permissions import club_admin_required


@club_admin_required
def club_settings(request, club_slug):
    """Allow club admins to edit the club's time zone, weight, and feature settings."""
    response = _handle(request, club_slug)
    if request.method == "POST" and response.status_code == 302:
        Club.objects.filter(pk=request.club.pk, settings_saved_at__isnull=True).update(
            settings_saved_at=timezone.now()
        )
    return response


def _settlement_message(result):
    parts = []
    for action, lines in (("Paid", result.paid), ("Cleared", result.cleared)):
        for line in lines.values():
            unit = "point" if abs(line.total) == 1 else "points"
            parts.append(f"{action} {line.label} ({line.total} {unit}).")
    for item in result.failed:
        unit = "point" if abs(item.points) == 1 else "points"
        parts.append(
            f"{item.character.name} has too few points. "
            f"{item.reason} ({item.points} {unit}) is still held."
        )
    return " ".join(parts)


def _with_settlement(message, result):
    paid = _settlement_message(result) if result else ""
    return f"{message} {paid}" if paid else message


def _held_choice(request, club, turn_on):
    """Return the held lines to show when downtime goes on, or None to go on."""
    if "downtime" not in turn_on or request.POST.get("confirm_held"):
        return None
    lines = held_summary(club)
    return lines if any(key in lines for key in CHOOSABLE) else None


def _pay_choice(request):
    if request.POST.get("confirm_held"):
        return [key for key in request.POST.getlist("pay") if key in CHOOSABLE]
    return CHOOSABLE


def _apply_features(request, club, turn_on, turn_off):
    """Switch features and return the downtime settlement, if there was one."""
    result = None
    for key in turn_on:
        if key == "downtime":
            result = turn_downtime_on(club, request.user, pay=_pay_choice(request))
        else:
            set_feature(club, key, True)
    for key in turn_off:
        set_feature(club, key, False)
    return result


def _handle(request, club_slug):
    club = request.club
    weight_settings, _ = ClubWeightSettings.objects.get_or_create(club=club)

    if request.method == "POST":
        form_key = request.POST.get("form")
        if form_key == "held_points":
            if not feature_enabled(club, "downtime"):
                return HttpResponseForbidden()
            pay = [key for key in request.POST.getlist("pay") if key in CHOOSABLE]
            result = settle_held_points(club, request.user, pay=pay)
            message = _settlement_message(result)
            if message:
                messages.success(request, message)
            else:
                messages.info(request, "No held points to pay.")
            return redirect("accounts:club_settings", club_slug=club.slug)
        if form_key == "all":
            return _save_all(request, club, weight_settings)
        if form_key == "features":
            # Features card ("Save features").
            form = ClubSettingsForm(instance=club)
            weight_form = ClubWeightSettingsForm(instance=weight_settings)
            features_form_bound = FeaturesForm(club, request.POST)

            if features_form_bound.is_valid():
                turn_on, turn_off = features_form_bound.changes()

                held = _held_choice(request, club, turn_on)
                needs_off_confirm = turn_off and not request.POST.get("confirm")
                if needs_off_confirm or held:
                    # Turning off a feature, or turning downtime on with held points,
                    # without confirm: show the confirm step. Do NOT save anything yet.
                    confirm_context = (
                        {key: open_work_for(club, [key])[key] for key in turn_off}
                        if turn_off
                        else None
                    )
                    # Pass both bound form (for posted values) and unbound form (for current state)
                    features_form_unbound = FeaturesForm(club)
                    context = _build_context(
                        club,
                        form,
                        weight_form,
                        features_form_unbound,
                        features_confirm=confirm_context,
                        features_form_posted=features_form_bound,
                        held_confirm=held,
                    )
                    return render(request, "accounts/clubs/settings.html", context)

                # Either no features turning off, or confirm=1 posted: save changes.
                result = _apply_features(request, club, turn_on, turn_off)

                # Build a human-readable summary of what changed.
                changed_labels = []
                for key in turn_on:
                    changed_labels.append(f"{_feature_label(key)} on")
                for key in turn_off:
                    changed_labels.append(f"{_feature_label(key)} off")

                if changed_labels:
                    message = f"Features saved: {', '.join(changed_labels)}."
                    messages.success(request, _with_settlement(message, result))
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
                if club.starting_level_notice_done_at is None:
                    club.starting_level_notice_done_at = timezone.now()
                club.save(
                    update_fields=[
                        "starting_level",
                        "require_starting_level",
                        "starting_level_notice_done_at",
                    ]
                )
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


def _save_all(request, club, weight_settings):
    """Validate every part of the one-form page, then save all or save nothing."""
    pets_on = feature_enabled(club, "pets")
    form = ClubSettingsForm(request.POST, instance=club)
    rules_form = RulesEditionForm(request.POST, instance=club)
    level_form = StartingLevelForm(request.POST, instance=club)
    weight_form = ClubWeightSettingsForm(request.POST, instance=weight_settings)
    features_form = FeaturesForm(club, request.POST)
    pets_form = PetSettingsForm(request.POST, instance=club) if pets_on else None
    ability_form = AbilityRulesForm(request.POST, instance=rules_for(club))
    hp_form = HitPointRuleForm(club, request.POST)
    parts = [form, rules_form, level_form, weight_form, features_form, ability_form, hp_form]
    if pets_form is not None:
        parts.append(pets_form)
    valid = all([part.is_valid() for part in parts])

    def render_page(**extra):
        # The ModelForms share the club instance and change it in memory.
        club.refresh_from_db()
        context = _build_context(
            club,
            form,
            weight_form,
            features_form,
            pets_form=pets_form,
            rules_form=rules_form,
            starting_level_form=level_form,
            ability_form=ability_form,
            hp_form=hp_form,
            **extra,
        )
        return render(request, "accounts/clubs/settings.html", context)

    if not valid:
        return render_page(all_errors=True)

    turn_on, turn_off = features_form.changes()
    held = _held_choice(request, club, turn_on)
    if (turn_off and not request.POST.get("confirm")) or held:
        confirm_context = (
            {key: open_work_for(club, [key])[key] for key in turn_off} if turn_off else None
        )
        return render_page(
            features_confirm=confirm_context, features_confirm_all=True, held_confirm=held
        )

    fields = {
        "timezone": form.cleaned_data["timezone"],
        "rules_edition": rules_form.cleaned_data["rules_edition"],
        "starting_level": level_form.cleaned_data["starting_level"],
        "require_starting_level": level_form.cleaned_data["require_starting_level"],
    }
    if club.starting_level_notice_done_at is None:
        fields["starting_level_notice_done_at"] = timezone.now()
    if pets_form is not None:
        fields["pet_sale_percent"] = pets_form.cleaned_data["pet_sale_percent"]
    with transaction.atomic():
        for name, value in fields.items():
            setattr(club, name, value)
        club.save(update_fields=list(fields))
        weight_form.save()
        ability_form.save()
        hp_form.save()
        result = _apply_features(request, club, turn_on, turn_off)

    message = "Club settings saved."
    changed = [f"{_feature_label(k)} on" for k in turn_on]
    changed += [f"{_feature_label(k)} off" for k in turn_off]
    if changed:
        message += f" Features: {', '.join(changed)}."
    messages.success(request, _with_settlement(message, result))
    return redirect("accounts:club_settings", club_slug=club.slug)


def _fold_values(club, rules):
    """One line per fold on the settings page, read from saved rows only."""
    fresh = Club.objects.get(pk=club.pk)
    on = sum(1 for f in FEATURES if feature_switch_on(fresh, f.key))
    methods = [
        METHOD_LABELS[key]
        for key in ("roll", "array", "point_buy", "free")
        if getattr(rules, f"{key}_on")
    ]
    hp_labels = {str(value): label for value, label in HitPointRuleForm.CHOICES}
    coin = ClubWeightSettings.objects.get_or_create(club=fresh)[0].count_coin_weight
    level = f"Level {fresh.starting_level}"
    if fresh.require_starting_level:
        level += ", required"
    return {
        "features": f"{on} of {len(FEATURES)} on",
        "timezone": fresh.timezone,
        "rules_edition": fresh.get_rules_edition_display(),
        "starting_level": level,
        "ability_scores": ", ".join(methods) or "None on",
        "hit_points": hp_labels.get(str(hit_points.rule_for(fresh)), ""),
        "weight": "Coin weight on" if coin else "Coin weight off",
        "pets": f"Sell for {fresh.pet_sale_percent}% of value",
    }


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
    ability_form=None,
    hp_form=None,
    all_errors=False,
    features_confirm_all=False,
    held_confirm=None,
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

    saved_rules = rules_for(club)
    if ability_form is None:
        ability_form = AbilityRulesForm(instance=saved_rules)

    if hp_form is None:
        hp_form = HitPointRuleForm(club)

    context = {
        "club": club,
        "has_cleared_points": ClearedHeldPoints.objects.for_club(club).exists(),
        "held_notice": held_summary(club) if feature_enabled(club, "downtime") else {},
        "fold_values": _fold_values(club, saved_rules),
        "hp_form": hp_form,
        "ability_form": ability_form,
        "starting_level_form": starting_level_form,
        "rules_form": rules_form,
        "form": form,
        "weight_form": weight_form,
        "features_form": features_form,
        "pets_form": pets_form,
        "show_pets": feature_enabled(club, "pets"),
        "show_session_settings": feature_enabled(club, "sessions"),
        "show_shop_settings": feature_enabled(club, "shops"),
        "all_errors": all_errors,
        "features_confirm_all": features_confirm_all,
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
    context["held_confirm"] = held_confirm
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

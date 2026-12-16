"""Admin review of custom species, class and background values (U517)."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from character_options import custom_values as cv
from character_options.forms import OptionForm
from character_options.kinds import KINDS, get_kind
from character_options.views import option_admin_required
from player_characters.models import Character

_NOTHING = "Nothing left to link."


def approvals_provider(request):
    """'Custom values to review' entry for club admins."""
    from django.urls import reverse

    club = getattr(request, "club", None)
    membership = getattr(request, "membership", None)
    user = getattr(request, "user", None)
    if club is None or membership is None or user is None:
        return None
    if not (user.is_superuser or membership.is_club_admin):
        return None
    return (
        "Custom species, classes and backgrounds",
        cv.pending_total(club),
        reverse("character_options:custom_values", args=[club.slug]),
    )


def _link_message(request, linked, skipped):
    if not linked and not skipped:
        messages.info(request, _NOTHING)
        return
    parts = []
    if linked:
        parts.append(f"Linked {len(linked)} character{'s' if len(linked) != 1 else ''}.")
    if skipped:
        names = ", ".join(c.name for c in skipped)
        parts.append(f"Skipped {names}: the class is already one of their added classes.")
    messages.success(request, " ".join(parts))


def _page(request, club, add_errors=None, status=200):
    groups = cv.pending_groups(club)
    for group in groups:
        kind = KINDS[group["kind"]]
        group["kind_label"] = kind.singular
        group["options"] = kind.model.objects.for_club(club).order_by("sort_order", "name")
        errors = (add_errors or {}).get((group["kind"], group["key"]))
        group["add_form"] = errors or OptionForm(
            club=club, kind_slug=group["kind"], initial={"name": group["display"]}
        )
    needing = [
        {**row, "kind_label": KINDS[row["kind"]].singular}
        for row in cv.options_needing_features(club)
    ]
    ctx = {"club": club, "groups": groups, "needing": needing, "active": "custom"}
    return render(request, "character_options/custom_values.html", ctx, status=status)


@option_admin_required
def custom_values(request, club):
    return _page(request, club)


def _kind_or_404(slug):
    return get_kind(slug)


@option_admin_required
@require_POST
def custom_add(request, club):
    kind = _kind_or_404(request.POST.get("kind", ""))
    key = request.POST.get("key", "")
    form = OptionForm(request.POST, club=club, kind_slug=kind.slug)
    if not form.is_valid():
        return _page(request, club, add_errors={(kind.slug, key): form}, status=400)
    option, (linked, skipped) = cv.add_and_link(
        club,
        kind.slug,
        key,
        form.cleaned_data["name"],
        form.cleaned_data.get("edition") or "",
        request.user,
    )
    _link_message(request, linked, skipped)
    return redirect(
        "character_options:feature_list",
        club_slug=club.slug,
        source_kind=kind.slug,
        source_pk=option.pk,
    )


@option_admin_required
@require_POST
def custom_match(request, club):
    kind = _kind_or_404(request.POST.get("kind", ""))
    option = get_object_or_404(
        kind.model.objects.for_club(club), pk=_int(request.POST.get("option"))
    )
    linked, skipped = cv.match_and_link(
        club, kind.slug, request.POST.get("key", ""), option, request.user
    )
    _link_message(request, linked, skipped)
    return redirect("character_options:custom_values", club_slug=club.slug)


@option_admin_required
@require_POST
def custom_keep(request, club):
    kind = _kind_or_404(request.POST.get("kind", ""))
    character = get_object_or_404(
        Character.objects.for_club(club), pk=_int(request.POST.get("character"))
    )
    pending = {c.pk for g in cv.pending_groups(club, kind.slug) for c in g["characters"]}
    if character.pk in pending:
        cv.keep_custom(club, kind.slug, character, request.user)
        messages.success(request, f"Kept the custom value on {character.name}.")
    else:
        messages.info(request, _NOTHING)
    return redirect("character_options:custom_values", club_slug=club.slug)


@option_admin_required
@require_POST
def custom_dismiss_prompt(request, club):
    kind = _kind_or_404(request.POST.get("kind", ""))
    option = get_object_or_404(
        kind.model.objects.for_club(club), pk=_int(request.POST.get("option"))
    )
    cv.dismiss_features_prompt(club, kind.slug, option)
    messages.success(request, "Prompt dismissed.")
    return redirect("character_options:custom_values", club_slug=club.slug)


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0

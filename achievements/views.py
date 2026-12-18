from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from accounts.features import feature_enabled
from accounts.permissions import admin_or_gm_required, is_club_admin, is_game_master
from accounts.scoping import club_get_object_or_404
from core.once import DUPLICATE_MESSAGE, DuplicateSubmit, use_once_token
from player_characters.models import Character

from . import services
from .forms import GiveAchievementForm
from .models import CharacterAchievement
from .rules import GROUP_FEATURES, GROUPS, all_rules, get_rule

GM_GROUP_LABEL = "Given by a game master"


def _sheet_url(character):
    return reverse(
        "characters:detail", kwargs={"club_slug": character.club.slug, "pk": character.pk}
    )


def _next_rows(club, character, earned_keys):
    """The first rule not yet earned in each group, with progress when the rule has a count."""
    rows = {}
    for rule in all_rules():
        if rule.group in rows or rule.key in earned_keys:
            continue
        feature = GROUP_FEATURES.get(rule.group)
        if feature and not feature_enabled(club, feature):
            continue
        item = {"title": rule.title, "text": rule.description}
        counts = rule.progress(character) if rule.progress else None
        if counts is not None:
            need = counts[1]
            item["have"] = min(counts[0], need)
            item["need"] = need
        rows[rule.group] = item
    return rows


def sheet_context(request, character):
    club = request.club
    can_manage = bool(club) and (
        is_club_admin(request.user, club) or is_game_master(request.user, club)
    )
    labels = dict(GROUPS)
    groups = {}
    gm_rows = []
    earned_keys = set()
    for row in services.achievements_for(character):
        if row.key:
            earned_keys.add(row.key)
            rule = get_rule(row.key)
            group = rule.group if rule else ""
            item = {
                "title": row.display_title,
                "earned_on": row.earned_on,
                "text": rule.description if rule else "",
            }
            groups.setdefault(group, []).append(item)
        else:
            item = {"title": row.title, "earned_on": row.earned_on, "text": row.note}
            if can_manage:
                item["remove_url"] = reverse(
                    "achievements:remove",
                    kwargs={
                        "club_slug": club.slug,
                        "pk": character.pk,
                        "achievement_pk": row.pk,
                    },
                )
            gm_rows.append(item)
    has_earned = bool(groups or gm_rows)
    upcoming = _next_rows(club, character, earned_keys) if club else {}
    result = [
        {"label": labels[key], "rows": groups.get(key, []), "next": upcoming.get(key)}
        for key, _label in GROUPS
        if key in groups or key in upcoming
    ]
    if gm_rows:
        result.append({"label": GM_GROUP_LABEL, "rows": gm_rows})
    context = {
        "achievement_groups": result,
        "has_earned": has_earned,
        "can_give": can_manage,
    }
    if can_manage:
        context["give_url"] = reverse(
            "achievements:give", kwargs={"club_slug": club.slug, "pk": character.pk}
        )
    return context


@admin_or_gm_required
def give(request, club_slug, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    if request.membership is None:
        raise PermissionDenied
    sheet_url = _sheet_url(character)
    if request.method == "POST":
        form = GiveAchievementForm(request.POST, club=request.club)
        if form.is_valid():
            try:
                with transaction.atomic():
                    use_once_token(request)
                    services.give(
                        character,
                        form.cleaned_data["title"],
                        form.cleaned_data["note"],
                        by=request.membership,
                        earned_on=form.cleaned_data["earned_on"],
                    )
            except DuplicateSubmit:
                messages.info(request, DUPLICATE_MESSAGE)
                return redirect(sheet_url)
            except ValueError as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(request, f"Gave {character.name} an achievement.")
                return redirect(sheet_url)
    else:
        form = GiveAchievementForm(club=request.club)
    return render(
        request,
        "achievements/give.html",
        {"form": form, "character": character, "sheet_url": sheet_url},
    )


@admin_or_gm_required
@require_http_methods(["GET", "POST"])
def remove(request, club_slug, pk, achievement_pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    row = get_object_or_404(
        CharacterAchievement.objects.for_club(request.club),
        pk=achievement_pk,
        character=character,
        key="",
    )
    sheet_url = _sheet_url(character)
    if request.method == "POST":
        services.remove(row)
        messages.success(request, f"Removed {row.title}.")
        return redirect(sheet_url)
    return render(
        request,
        "achievements/remove.html",
        {"row": row, "character": character, "sheet_url": sheet_url},
    )

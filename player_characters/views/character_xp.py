"""Views for adding XP and leveling up a character (S2)."""

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters import classes
from player_characters.access import owns_character
from player_characters.life import can_act
from player_characters.models import Character
from player_characters.xp_levels import level_for_xp
from rewards.models import SelfXP
from rewards.states import played_sessions

MAX_XP_CAP = 10_000_000
MAX_XP_ADD = 1_000_000


class AddXPForm(forms.Form):
    xp = forms.IntegerField(min_value=1, max_value=MAX_XP_ADD)


@club_member_required
@require_POST
def add_xp(request, club_slug, pk):
    """Add XP to the character. Owner only, alive and not archived."""
    character = club_get_object_or_404(request, Character, pk=pk)
    if not owns_character(request.user, character) or not can_act(character):
        raise PermissionDenied

    form = AddXPForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Enter a whole number between 1 and 1,000,000.")
        return _redirect_back(request, club_slug, pk)

    xp_to_add = form.cleaned_data["xp"]

    with transaction.atomic():
        locked = Character.objects.select_for_update().get(pk=character.pk)
        if locked.xp is None:
            messages.error(request, "Set starting XP in the edit form first.")
            return _redirect_back(request, club_slug, pk)
        new_total = locked.xp + xp_to_add
        if new_total > MAX_XP_CAP:
            messages.error(request, f"Total XP would exceed {MAX_XP_CAP:,}.")
            return _redirect_back(request, club_slug, pk)
        locked.xp = new_total
        locked.save(update_fields=["xp"])
        sessions = played_sessions(request.club, [locked.pk])[locked.pk]
        SelfXP.objects.create(
            character=locked,
            session=sessions[0] if sessions else None,
            amount=xp_to_add,
            added_by=request.user,
        )

    messages.success(request, f"Added {xp_to_add:,} XP. Total: {new_total:,}.")
    return _redirect_back(request, club_slug, pk)


@club_member_required
@require_POST
def level_up(request, club_slug, pk):
    """Level up the character to the XP-allowed level. Owner only, alive and not archived."""
    character = club_get_object_or_404(request, Character, pk=pk)
    if not owns_character(request.user, character) or not can_act(character):
        raise PermissionDenied

    level_str = request.POST.get("level", "").strip()
    if not level_str.isdigit():
        messages.error(request, "Invalid level.")
        return _redirect_back(request, club_slug, pk)

    posted_level = int(level_str)
    if character.xp is None:
        messages.error(request, "Set starting XP in the edit form first.")
        return _redirect_back(request, club_slug, pk)

    xp_level = level_for_xp(character.xp)
    if character.level is None or character.level >= xp_level or posted_level != xp_level:
        messages.error(request, "Level up not available or stale request.")
        return _redirect_back(request, club_slug, pk)

    with transaction.atomic():
        locked = Character.objects.select_for_update().get(pk=character.pk)
        # Re-check after lock
        if (
            locked.level is None
            or locked.level >= level_for_xp(locked.xp)
            or posted_level != level_for_xp(locked.xp)
        ):
            messages.error(request, "Level up not available or stale request.")
            return _redirect_back(request, club_slug, pk)
        entries = _class_entries(request, locked, posted_level)
        if entries is None:
            messages.error(request, "Level up not available or stale request.")
            return _redirect_back(request, club_slug, pk)
        try:
            classes.level_up(locked, to_level=posted_level, classes=entries, by=request.membership)
        except classes.ClassLevelError:
            messages.error(request, "Level up not available or stale request.")
            return _redirect_back(request, club_slug, pk)

    messages.success(request, f"{locked.name} is now level {posted_level}.")
    next_url = _next_url(request, club_slug, pk)
    return redirect(f"{next_url}?leveled={posted_level}")


def _class_entries(request, locked, posted_level):
    """Read the class select of each gained level. Return None for a bad value.

    An entry is None (first class) or the ``CharacterClass`` of an offered class.
    """
    offered = {
        str(r.character_class.pk): r.character_class
        for r in classes.level_up_choices(locked)
        if not r.is_first
    }
    entries = []
    for level in range(locked.level + 1, posted_level + 1):
        value = request.POST.get(f"class_for_{level}", "").strip()
        if value in ("", "first"):
            entries.append(None)
        elif value in offered:
            entries.append(offered[value])
        else:
            return None
    return entries


def _next_url(request, club_slug, pk):
    """Return a safe redirect URL, falling back to the character detail."""
    next_path = request.POST.get("next", "")
    if next_path and url_has_allowed_host_and_scheme(
        next_path, allowed_hosts=None, require_https=request.is_secure()
    ):
        if next_path.startswith("/"):
            return next_path
    return reverse("characters:detail", kwargs={"club_slug": club_slug, "pk": pk})


def _redirect_back(request, club_slug, pk):
    return redirect(_next_url(request, club_slug, pk))

"""Views for adding XP and leveling up a character (S2)."""

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST
from django.views.decorators.vary import vary_on_headers

from accounts.htmx import htmx_or_redirect, is_htmx, set_hx_headers
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters import classes, levelup
from player_characters.access import owns_character
from player_characters.life import can_act
from player_characters.models import Character
from player_characters.xp_adjust import (
    ACTIONS,
    MAX_XP_STEP,
    NOTE_MAX,
    BlankXPError,
    XPError,
    adjust_xp,
    can_adjust_xp,
    new_total,
    recent_xp_changes,
)
from player_characters.xp_levels import level_for_xp, standing


class AddXPForm(forms.Form):
    xp = forms.IntegerField(min_value=1, max_value=MAX_XP_STEP)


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

    try:
        _, total = adjust_xp(
            character, action="add", amount=xp_to_add, user=request.user, club=request.club
        )
    except BlankXPError:
        messages.error(request, "Set starting XP in Adjust XP first.")
    except XPError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Added {xp_to_add:,} XP. Total: {total:,}.")
    return _redirect_back(request, club_slug, pk)


class AdjustXPForm(forms.Form):
    action = forms.ChoiceField(
        choices=[(action, action) for action in ACTIONS],
        error_messages={
            "required": "Choose whether to add, subtract or set XP.",
            "invalid_choice": "Choose whether to add, subtract or set XP.",
        },
    )
    amount = forms.IntegerField()
    note = forms.CharField(max_length=NOTE_MAX, required=False)


@club_member_required
@require_http_methods(["GET", "POST"])
@vary_on_headers("HX-Request")
def adjust_xp_view(request, club_slug, pk):
    """Preview or apply an XP change by the owner, a game master or a club admin."""
    character = club_get_object_or_404(request, Character, pk=pk)
    if not can_adjust_xp(request.user, character):
        raise PermissionDenied

    if request.method == "GET":
        if not is_htmx(request):
            return _redirect_back(request, club_slug, pk)
        data = request.GET
        form = AdjustXPForm(data)
        total = None
        errors = []
        if data.get("amount"):
            if form.is_valid():
                try:
                    total = new_total(
                        character.xp,
                        form.cleaned_data["action"],
                        form.cleaned_data["amount"],
                    )
                except XPError as exc:
                    errors = [str(exc)]
            else:
                errors = [error for field in (form.errors or {}).values() for error in field]
        return _adjust_modal(request, character, data, errors=errors, total=total)

    form = AdjustXPForm(request.POST)
    if not form.is_valid():
        errors = [error for field in (form.errors or {}).values() for error in field]
    else:
        action = form.cleaned_data["action"]
        amount = form.cleaned_data["amount"]
        try:
            _, total = adjust_xp(
                character,
                action=action,
                amount=amount,
                user=request.user,
                club=request.club,
                note=form.cleaned_data["note"],
            )
        except XPError as exc:
            character.refresh_from_db(fields=["xp", "level"])
            errors = [str(exc)]
        else:
            message = {
                "add": f"Added {amount:,} XP. Total: {total:,}.",
                "subtract": f"Took off {amount:,} XP. Total: {total:,}.",
                "set": f"Set XP to {total:,}.",
            }[action]
            next_url = _next_url(request, club_slug, pk)
            edit_url = reverse("characters:edit", kwargs={"club_slug": club_slug, "pk": pk})
            if is_htmx(request) and next_url == edit_url:
                response = render(
                    request, "player_characters/characters/_edit_xp_total.html", {"xp": total}
                )
                response["HX-Retarget"] = "#edit-xp-total"
                response["HX-Reswap"] = "outerHTML"
                return set_hx_headers(
                    response,
                    trigger={
                        "appModalClose": True,
                        "toast": {"message": message, "type": "success"},
                    },
                )
            messages.success(request, message)
            return htmx_or_redirect(request, next_url)

    if is_htmx(request):
        return _adjust_modal(request, character, request.POST, errors=errors)
    for error in errors:
        messages.error(request, error)
    return _redirect_back(request, club_slug, pk)


def _adjust_modal(request, character, data, *, errors, total=None):
    xp_standing = standing(character.xp, character.level)
    default_action = "set" if character.xp is None else "add"
    default_amount = xp_standing["start"] if character.xp is None else ""
    if "action" not in data and not errors and character.xp is None:
        total = default_amount

    unlock_level = None
    if total is not None and character.level is not None:
        preview_level = level_for_xp(total)
        if preview_level > character.level:
            unlock_level = preview_level
    return render(
        request,
        "player_characters/characters/_xp_adjust_modal.html",
        {
            "character": character,
            "standing": xp_standing,
            "action": data.get("action", default_action) if character.xp is not None else "set",
            "amount": data.get("amount", default_amount),
            "next": data.get("next", ""),
            "errors": errors,
            "total": total,
            "unlock_level": unlock_level,
            "need_note": not owns_character(request.user, character),
            "note": data.get("note", ""),
            "history": recent_xp_changes(character),
        },
    )


@club_member_required
@require_POST
def level_up(request, club_slug, pk):
    """Level up the character to the XP-allowed level. Owner only, alive and not archived."""
    character = club_get_object_or_404(request, Character, pk=pk)
    if not owns_character(request.user, character) or not can_act(character):
        raise PermissionDenied

    level_str = request.POST.get("level", "").strip()
    if not level_str.isdigit():
        messages.error(request, "That level did not work. Open your sheet again and try once more.")
        return _redirect_back(request, club_slug, pk)

    posted_level = int(level_str)
    if character.xp is None:
        messages.error(request, "Set starting XP in Adjust XP first.")
        return _redirect_back(request, club_slug, pk)

    xp_level = level_for_xp(character.xp)
    if character.level is None or character.level >= xp_level or posted_level != xp_level:
        messages.error(
            request, "You cannot level up right now. Open your sheet again and check your XP."
        )
        return _redirect_back(request, club_slug, pk)

    with transaction.atomic():
        locked = Character.objects.select_for_update().get(pk=character.pk)
        # Re-check after lock
        if (
            locked.level is None
            or locked.level >= level_for_xp(locked.xp)
            or posted_level != level_for_xp(locked.xp)
        ):
            messages.error(
                request, "You cannot level up right now. Open your sheet again and check your XP."
            )
            return _redirect_back(request, club_slug, pk)
        entries = _class_entries(request, locked, posted_level)
        if entries is None:
            messages.error(
                request, "You cannot level up right now. Open your sheet again and check your XP."
            )
            return _redirect_back(request, club_slug, pk)
        try:
            classes.level_up(locked, to_level=posted_level, classes=entries, by=request.membership)
        except classes.ClassLevelError:
            messages.error(
                request, "You cannot level up right now. Open your sheet again and check your XP."
            )
            return _redirect_back(request, club_slug, pk)

    messages.success(request, f"{locked.name} is now level {posted_level}.")
    if not locked.setup_open:
        run_url = levelup.next_url(request, locked, None)
        if run_url is not None and "?leveled=" not in run_url:
            levelup.start_run(request, locked)
            return redirect(run_url)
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

"""The setup checklist, resume link and finish actions."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST, require_safe

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from character_ac import unworn, wearing
from character_build import adjustments
from player_characters import setup
from player_characters.access import can_edit_character
from player_characters.models import Character


def _editable_character(request, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    if not can_edit_character(request.user, character):
        raise PermissionDenied
    return character


@club_member_required
@require_safe
def hub(request, club_slug, pk):
    character = _editable_character(request, pk)
    if not character.setup_open:
        return redirect(setup.sheet_url(character))

    rows = setup.steps(character, show_bonus=character.owner.user_id == request.user.pk)
    progress = setup.progress_from_steps(rows)
    blockers = setup.blockers(rows)
    wear_gear = (
        unworn.unworn_gear(character) if adjustments.can_adjust(request.user, character) else None
    )
    return render(
        request,
        "player_characters/characters/setup_hub.html",
        {
            "character": character,
            "title": f"Set up {character.name}",
            "sheet_url": setup.sheet_url(character),
            "steps": rows,
            "progress": progress,
            "current": progress.step.key if progress.step else None,
            "blockers": blockers,
            "still_open": setup.still_open(rows),
            "can_finish": not blockers,
            "wear_gear": wear_gear or None,
            "wear_names": " and ".join(i.name for i in wear_gear.items) if wear_gear else "",
            "class_hint": setup.needs_class_for_gear(character),
        },
    )


@club_member_required
@require_safe
def setup_next(request, club_slug, pk):
    character = _editable_character(request, pk)
    if not character.setup_open:
        return redirect(setup.sheet_url(character))
    step = setup.next_step(character)
    return redirect(step.url if step else setup.hub_url(character))


def _wear_gear(request, character, message):
    """Wear the unworn armour and shield. Return the message to show."""
    gear = unworn.unworn_gear(character)
    if not gear:
        return message
    try:
        with transaction.atomic():
            if gear.armor:
                wearing.set_mark(character, gear.armor, "armor", request.membership)
            if gear.shield:
                wearing.set_mark(character, gear.shield, "shield", request.membership)
    except wearing.WearError as error:
        messages.warning(request, str(error))
        return message
    names = " and ".join(item.name for item in gear.items)
    return f"{message} {names} now count{'s' if len(gear.items) == 1 else ''} for AC."


@club_member_required
@require_POST
def finish(request, club_slug, pk):
    character = _editable_character(request, pk)
    if not character.setup_open:
        return redirect(setup.sheet_url(character))

    action = request.POST.get("action")
    if action == "ready":
        rows = setup.steps(character)
        blocked = setup.blockers(rows)
        if blocked:
            names = ", ".join(row.label for row in blocked)
            messages.error(request, f"Finish {names} before you mark {character.name} ready.")
            return redirect(setup.hub_url(character))
        message = f"{character.name} is ready to play."
        if setup.still_open(rows):
            message += " Open steps stay on your dashboard."
        if request.POST.get("wear_gear") and adjustments.can_adjust(request.user, character):
            message = _wear_gear(request, character, message)
    elif action == "stop":
        message = (
            f"You stopped the setup guide for {character.name}. Open to-dos stay on your list."
        )
    else:
        return HttpResponseBadRequest("Choose ready or stop.")

    Character.objects.filter(pk=character.pk).update(setup_open=False)
    messages.success(request, message)
    return redirect(setup.sheet_url(character))

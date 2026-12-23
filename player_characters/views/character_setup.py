"""The setup checklist, resume link and finish actions."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST, require_safe

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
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

    rows = setup.steps(character)
    progress = setup.progress_from_steps(rows)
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
            "all_required_done": progress.left == 0,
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


@club_member_required
@require_POST
def finish(request, club_slug, pk):
    character = _editable_character(request, pk)
    if not character.setup_open:
        return redirect(setup.sheet_url(character))

    action = request.POST.get("action")
    if action == "ready":
        if setup.progress(character).left:
            messages.error(request, "Complete the required steps before you finish setup.")
            return redirect(setup.hub_url(character))
        message = f"{character.name} is ready to play."
    elif action == "stop":
        message = (
            f"You stopped the setup guide for {character.name}. Open to-dos stay on your list."
        )
    else:
        return HttpResponseBadRequest("Choose ready or stop.")

    Character.objects.filter(pk=character.pk).update(setup_open=False)
    messages.success(request, message)
    return redirect(setup.sheet_url(character))

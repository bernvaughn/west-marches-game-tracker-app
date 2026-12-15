"""The Classes page: correct class levels and read the level history."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from accounts.permissions import club_member_required, is_club_admin, is_game_master
from accounts.scoping import club_get_object_or_404
from player_characters import classes as class_service
from player_characters import life
from player_characters.access import can_edit_character
from player_characters.forms_classes import ClassLevelsForm
from player_characters.models import Character


@club_member_required
@require_http_methods(["GET", "POST"])
def classes(request, club_slug, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    if not can_edit_character(request.user, character):
        raise PermissionDenied
    club = request.club
    staff = is_game_master(request.user, club) or is_club_admin(request.user, club)
    rows = class_service.class_rows(character)
    has_class = bool(rows) and character.level is not None
    can_save = has_class and (staff or life.can_act(character))
    multiclassing_on = class_service.multiclassing_enabled(club)
    form = None
    if request.method == "POST":
        if not can_save:
            raise PermissionDenied
        form = ClassLevelsForm(request.POST, character=character, allow_add=multiclassing_on)
        status = 200
        if form.is_valid():
            try:
                row = class_service.set_class_levels(
                    character,
                    form.levels(),
                    by=request.membership,
                    note=form.cleaned_data["note"],
                )
            except class_service.ClassLevelError as exc:
                form.add_error(None, exc.message)
                status = 400
            else:
                if row is None:
                    messages.info(request, "Nothing changed.")
                else:
                    messages.success(
                        request,
                        f"Classes saved. {character.class_summary}, total level {character.level}.",
                    )
                return redirect("characters:classes", club_slug=club.slug, pk=character.pk)
        else:
            status = 400
    elif can_save:
        form = ClassLevelsForm(character=character, allow_add=multiclassing_on)
        status = 200
    else:
        status = 200
    context = {
        "character": character,
        "club": club,
        "form": form,
        "rows": rows,
        "has_class": has_class,
        "can_save": can_save,
        "block_reason": life.act_block_reason(character) if has_class and not can_save else "",
        "multiclassing_on": multiclassing_on,
        "changes": character.level_changes.select_related("by__user"),
    }
    return render(request, "player_characters/characters/classes.html", context, status=status)

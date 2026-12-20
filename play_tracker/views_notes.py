"""Save the notes and conditions of a play copy. They stay out of Undo."""

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.permissions import club_member_required
from player_characters import life

from . import access
from .forms_notes import NotesForm
from .models import PlayCopy

READ_ONLY = "This play copy is read only."


def _wants_json(request):
    return "application/json" in request.headers.get("Accept", "")


def _read_only(request):
    if _wants_json(request):
        return JsonResponse({"errors": {"__all__": [READ_ONLY]}}, status=409)
    return HttpResponse(READ_ONLY, status=409, content_type="text/plain")


@club_member_required
@require_POST
def notes(request, club_slug, copy_pk):
    copy = access.get_copy_or_404(request, copy_pk)
    if not access.can_track(request.user, copy):
        return _read_only(request)
    back = (
        reverse("play_tracker:play_copy", args=[request.club.slug, copy.pk]) + "?tab=notes#pc-notes"
    )
    form = NotesForm(request.POST)
    if not form.is_valid():
        if _wants_json(request):
            return JsonResponse({"errors": form.errors.get_json_data()}, status=400)
        for error in form.errors.values():
            messages.error(request, " ".join(error))
        return _see_other(back)
    with transaction.atomic():
        locked = PlayCopy.objects.select_for_update().select_related("character").get(pk=copy.pk)
        if locked.deleted_at is not None or not life.can_act(locked.character):
            return _read_only(request)
        locked.notes = form.cleaned_data["notes"]
        locked.conditions = form.cleaned_data["conditions"]
        locked.save(update_fields=["notes", "conditions", "updated_at"])
    if _wants_json(request):
        return JsonResponse({"notes_length": len(locked.notes), "conditions": locked.conditions})
    messages.success(request, "Notes saved.")
    return _see_other(back)


def _see_other(url):
    response = HttpResponse(status=303)
    response["Location"] = url
    return response

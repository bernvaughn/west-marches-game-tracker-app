"""Views for marking starting items done / undo (club admin)."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from accounts.htmx import htmx_or_redirect
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from starting_equipment.lock import (
    StartingItemsMarkError,
    mark_starting_items_done,
    undo_starting_items_done,
)

from ..models import Character


@club_member_required
@require_POST
def starting_items_mark_done(request, club_slug, pk):
    """Mark starting items as done (POST only, club admin)."""
    character = club_get_object_or_404(request, Character, pk=pk)

    sheet_url = redirect("characters:detail", club_slug=club_slug, pk=character.pk).url

    try:
        mark_starting_items_done(character, by=request.user)
    except PermissionDenied:
        raise
    except StartingItemsMarkError as exc:
        messages.error(request, str(exc))
        return htmx_or_redirect(request, sheet_url)

    messages.success(request, "Starting items marked done.")
    return htmx_or_redirect(request, sheet_url)


@club_member_required
@require_POST
def starting_items_undo(request, club_slug, pk):
    """Undo starting items mark (POST only, club admin)."""
    character = club_get_object_or_404(request, Character, pk=pk)

    sheet_url = redirect("characters:detail", club_slug=club_slug, pk=character.pk).url

    try:
        undo_starting_items_done(character, by=request.user)
    except PermissionDenied:
        raise
    except StartingItemsMarkError as exc:
        messages.error(request, str(exc))
        return htmx_or_redirect(request, sheet_url)

    messages.success(request, "Starting items mark undone.")
    return htmx_or_redirect(request, sheet_url)

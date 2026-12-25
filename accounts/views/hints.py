"""Dismiss a dashboard hint for the signed-in member or one of their characters."""

from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from core.redirects import safe_next_url

from .. import hints
from ..htmx import is_htmx
from ..permissions import club_member_required
from ..scoping import club_get_object_or_404


@require_POST
@club_member_required
def dismiss(request, club_slug):
    """Hide the hint ``key`` for this member, or for ``character`` if it is theirs."""
    from player_characters.models import Character

    membership = request.membership
    if membership is None:
        raise PermissionDenied
    key = request.POST.get("key", "")
    if not hints.valid_key(key):
        return HttpResponseBadRequest("Bad hint key")
    character = None
    raw = request.POST.get("character")
    if raw:
        if not raw.isdigit():
            raise Http404
        character = club_get_object_or_404(request, Character, pk=int(raw))
        if character.owner_id != membership.id:
            raise Http404
    hints.dismiss(membership, key, character)
    if is_htmx(request):
        response = HttpResponse("")
        response["HX-Trigger"] = "todoChanged"
        return response
    target = safe_next_url(request, request.POST.get("next"))
    return redirect(target or reverse("accounts:player_dashboard", args=[request.club.slug]))

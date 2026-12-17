"""Ctrl+K search: club-scoped JSON results for characters, items, shops, quests and people."""

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from accounts.permissions import club_member_required
from accounts.search import search_all


@club_member_required
@require_GET
def search(request, club_slug):
    return JsonResponse({"results": search_all(request, request.GET.get("q", ""))})

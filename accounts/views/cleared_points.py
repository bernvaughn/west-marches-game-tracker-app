"""A read-only list of the held downtime points that a club admin cleared."""

from django.core.paginator import Paginator
from django.shortcuts import render
from django.views.decorators.http import require_GET

from downtime.models import ClearedHeldPoints
from play_sessions.core import to_club_local

from ..permissions import club_admin_required

PAGE_SIZE = 50


def _who(user):
    if user is None:
        return "a removed account"
    return user.display_name or user.email or "a removed account"


@club_admin_required
@require_GET
def cleared_points(request, club_slug):
    club = request.club
    records = (
        ClearedHeldPoints.objects.for_club(club)
        .select_related("cleared_by")
        .order_by("-cleared_at", "-pk")
    )
    page = Paginator(records, PAGE_SIZE).get_page(request.GET.get("page"))
    for record in page:
        record.points_abs = abs(record.points)
        record.cleared_by_label = _who(record.cleared_by)
        record.cleared_local = to_club_local(club, record.cleared_at)
    return render(
        request,
        "accounts/clubs/cleared_points.html",
        {"club": club, "page": page},
    )

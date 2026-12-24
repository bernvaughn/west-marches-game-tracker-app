"""Approval provider: table updates the viewer can finalize."""

from django.urls import reverse

from accounts.apps import is_gm_or_admin

from .models import TableUpdate
from .table_access import can_finalize_table


def pending_table_updates(request):
    club = getattr(request, "club", None)
    if club is None or not is_gm_or_admin(request):
        return None
    updates = (
        TableUpdate.objects.for_club(club)
        .filter(status=TableUpdate.Status.PENDING)
        .select_related("table__session__club", "table__gm")
        .order_by("created", "pk")
    )
    mine = [u for u in updates if can_finalize_table(request.user, u.table)]
    if not mine:
        return ("Table updates", 0, "")
    first = mine[0]
    url = reverse("play_sessions:table_update", args=[club.slug, first.table.session_id, first.pk])
    return ("Table updates", len(mine), url)

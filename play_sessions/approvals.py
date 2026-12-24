"""Approval provider: table updates the viewer can finalize."""

from django.db.models import Q
from django.urls import reverse

from accounts.apps import is_gm_or_admin

from .models import TableUpdate


def pending_table_updates(request):
    """Mirror `can_finalize_table` in one query: admins see all, GMs see their own."""
    club = getattr(request, "club", None)
    if club is None or not is_gm_or_admin(request):
        return None
    user = request.user
    updates = TableUpdate.objects.for_club(club).filter(status=TableUpdate.Status.PENDING)
    membership = request.membership
    if not (user.is_superuser or (membership and membership.is_club_admin)):
        updates = updates.filter(
            Q(table__is_default=True)
            | Q(table__gm=user, table__gm_is_guest=False)
            | (Q(table__gm_is_guest=True) & ~Q(table__gm=user))
        )
    rows = list(updates.order_by("created", "pk").values_list("pk", "table__session_id"))
    if not rows:
        return ("Table updates", 0, "")
    pk, session_id = rows[0]
    return (
        "Table updates",
        len(rows),
        reverse("play_sessions:table_update", args=[club.slug, session_id, pk]),
    )

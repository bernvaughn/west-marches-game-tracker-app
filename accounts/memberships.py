from django.db import transaction
from django.utils import timezone

from agent_access.revocation import revoke_for_user_in_club

from .models import Membership


def deactivate_membership(club, membership, *, by, reason, note=""):
    """End a membership and clear its roles. Return an error text, or None when it worked."""
    with transaction.atomic():
        current = Membership.objects.current().select_for_update().filter(club=club)
        admins = {m.pk for m in current if m.is_club_admin}
        if admins == {membership.pk}:
            return "This club needs at least one club admin."
        current.filter(pk=membership.pk).update(
            deactivated_at=timezone.now(),
            deactivated_by=by,
            deactivated_reason=reason,
            deactivated_note=note,
            is_club_admin=False,
            is_game_master=False,
        )
        revoke_for_user_in_club(membership.user, club, "membership_deactivated")
    return None

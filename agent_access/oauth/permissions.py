from django.db.models import Q
from oauth2_provider.dcr import enforce_csrf
from oauth2_provider.utils import parse_bearer_token

from accounts.models import Membership


class ClubAdminOrGameMasterDCRPermission:
    """
    Allow OAuth client registration only to authenticated users who are
    current club admins or game masters in at least one club that is not archived.
    """

    def has_permission(self, request) -> bool:
        # Must be authenticated
        if not (request.user and request.user.is_authenticated):
            return False

        # Bearer token requests bypass CSRF (browsers never send cross-site)
        is_bearer = parse_bearer_token(request.headers.get("Authorization", "")) is not None
        if not is_bearer and not enforce_csrf(request):
            return False

        memberships = Membership.objects.current().filter(
            user=request.user, club__archived_at__isnull=True
        )
        if memberships.filter(Q(is_club_admin=True) | Q(is_game_master=True)).exists():
            return True
        from play_sessions.table_access import guest_tables

        return any(
            guest_tables(request.user, m.club).exists() for m in memberships.select_related("club")
        )

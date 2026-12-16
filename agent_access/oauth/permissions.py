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
        is_bearer = parse_bearer_token(request.META.get("HTTP_AUTHORIZATION", "")) is not None
        if not is_bearer and not enforce_csrf(request):
            return False

        return (
            Membership.objects.current()
            .filter(user=request.user, club__archived_at__isnull=True)
            .filter(Q(is_club_admin=True) | Q(is_game_master=True))
            .exists()
        )

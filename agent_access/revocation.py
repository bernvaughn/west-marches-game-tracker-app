from django.db import transaction
from django.utils import timezone
from oauth2_provider.models import (
    get_access_token_model,
    get_grant_model,
    get_refresh_token_model,
)

from .models import AgentConnection, TokenAuditLog


def revoke_all_for_user(user, source):
    """Revoke every live connection and delete every OAuth token of the user.

    Returns the number of connections revoked.
    """
    with transaction.atomic():
        conns = list(AgentConnection.objects.filter(user=user, revoked_at__isnull=True))
        if conns:
            AgentConnection.objects.filter(pk__in=[c.pk for c in conns]).update(
                revoked_at=timezone.now()
            )
            TokenAuditLog.objects.bulk_create(
                TokenAuditLog(
                    action=TokenAuditLog.Action.REVOKE,
                    connection=c,
                    user=user,
                    club_id=c.club_id,
                    metadata={"source": source},
                )
                for c in conns
            )
        get_refresh_token_model().objects.filter(user=user).delete()
        get_access_token_model().objects.filter(user=user).delete()
        get_grant_model().objects.filter(user=user).delete()
    return len(conns)


def on_password_set(sender, user, source, revoke_agents, **kwargs):
    if revoke_agents:
        revoke_all_for_user(user, source)

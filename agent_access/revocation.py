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


def revoke_for_user_in_club(user, club, source):
    """Revoke the user's live connections in one club and drop their OAuth tokens.

    Tokens and grants go by client, because an OAuth token has no club. A client that still
    has a live connection of the user in another club keeps its tokens.
    Returns the number of connections revoked.
    """
    with transaction.atomic():
        conns = list(AgentConnection.objects.filter(user=user, club=club, revoked_at__isnull=True))
        if not conns:
            return 0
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
        app_ids = {
            c.oauth_application_id
            for c in conns
            if c.kind == AgentConnection.Kind.OAUTH and c.oauth_application_id
        }
        app_ids -= set(
            AgentConnection.objects.filter(
                user=user, oauth_application_id__in=app_ids, revoked_at__isnull=True
            ).values_list("oauth_application_id", flat=True)
        )
        if app_ids:
            for getter in (get_refresh_token_model, get_access_token_model, get_grant_model):
                getter().objects.filter(user=user, application_id__in=app_ids).delete()
    return len(conns)


def on_password_set(sender, user, source, revoke_agents, **kwargs):
    if revoke_agents:
        revoke_all_for_user(user, source)

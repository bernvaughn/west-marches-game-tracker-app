"""Bearer authentication for the MCP endpoint: personal tokens and OAuth access tokens."""

from django.utils import timezone

from accounts.permissions import is_game_master, membership_in
from accounts.plan_limits import plan_allows

from .models import AgentConnection, TokenAuditLog
from .tokens import hash_secret


def token_authenticator(raw):
    return (
        AgentConnection.objects.filter(kind=AgentConnection.Kind.TOKEN, token_hash=hash_secret(raw))
        .select_related("user", "club")
        .first()
    )


def oauth_authenticator(raw):
    """Map a valid OAuth access token to its connection. The caller checks revocation."""
    from .oauth.tokens import connection_for_access_token

    return connection_for_access_token(raw)


def guest_scope(user, club):
    """Return None for a GM, else the open guest tables of the user (empty: no access)."""
    if is_game_master(user, club):
        return None
    if membership_in(user, club.pk) is None:
        return []
    from play_sessions.table_access import guest_tables

    return list(guest_tables(user, club))


AUTHENTICATORS = [token_authenticator, oauth_authenticator]


def authenticate_bearer(header):
    """Return the live AgentConnection for an Authorization header, or None."""
    if not header:
        return None
    scheme, _, raw = header.partition(" ")
    raw = raw.strip()
    if scheme.lower() != "bearer" or not raw:
        return None
    for authenticator in AUTHENTICATORS:
        connection = authenticator(raw)
        if connection is None:
            continue
        if connection.revoked_at is not None or not connection.user.is_active:
            return None
        # Check if token is expired
        if connection.is_expired:
            # Log the expire action
            TokenAuditLog.objects.create(
                action=TokenAuditLog.Action.EXPIRE,
                connection=connection,
                user=connection.user,
                club=connection.club,
            )
            return None
        # Log token use for token connections
        if authenticator == token_authenticator:
            TokenAuditLog.objects.create(
                action=TokenAuditLog.Action.USE,
                connection=connection,
                user=connection.user,
                club=connection.club,
            )
        club = connection.club
        if club.is_archived or not plan_allows(club, "agent_access"):
            return None
        tables = guest_scope(connection.user, connection.club)
        if tables is not None and not tables:
            return None
        connection.guest_tables = tables
        AgentConnection.objects.filter(pk=connection.pk).update(last_used_at=timezone.now())
        return connection
    return None

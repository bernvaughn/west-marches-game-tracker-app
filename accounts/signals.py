"""Signals sent by the accounts app."""

from django.db import transaction
from django.dispatch import Signal

# Keyword args: user, source, revoke_agents.
password_set = Signal()

SELF_CHANGE = "self_change"
EMAIL_RESET = "email_reset"
ADMIN_TEMPORARY = "admin_temporary"
WELCOME = "welcome"
SOURCES = (SELF_CHANGE, EMAIL_RESET, ADMIN_TEMPORARY, WELCOME)


def send_password_set(user, source, revoke_agents=None):
    """Send password_set once the current transaction commits."""
    if revoke_agents is None:
        revoke_agents = source != SELF_CHANGE
    transaction.on_commit(
        lambda: password_set.send(
            sender=type(user), user=user, source=source, revoke_agents=revoke_agents
        )
    )

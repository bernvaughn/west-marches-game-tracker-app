"""Welcome email hooks registration.

A new password ends every unused welcome sign-in link of the person.
"""

from accounts.signals import password_set
from mail.tokens import revoke_all


def _revoke_welcome_links(sender, user, **kwargs):
    revoke_all("welcome", user)


def register():
    """Register welcome email hooks. Called from MailConfig.ready()."""
    password_set.connect(_revoke_welcome_links, dispatch_uid="mail_welcome_revoke_on_password_set")

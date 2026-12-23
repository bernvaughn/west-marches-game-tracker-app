"""Welcome email hooks registration.

A new password ends every unused welcome, email change and password reset
link of the person.
"""

from accounts.signals import password_set
from mail.tokens import revoke_all


def _revoke_emailed_links(sender, user, **kwargs):
    for kind in ("welcome", "email_change", "password_reset"):
        revoke_all(kind, user)


def register():
    """Register welcome email hooks. Called from MailConfig.ready()."""
    password_set.connect(_revoke_emailed_links, dispatch_uid="mail_welcome_revoke_on_password_set")

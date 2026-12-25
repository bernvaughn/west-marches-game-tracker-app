"""Password reset and password-changed notice hooks registration."""

from django.contrib.auth.hashers import get_hasher, identify_hasher
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from mail.builders import render_email, subject_line
from mail.service import queue_email


def register():
    """Register password-related hooks. Called from MailConfig.ready()."""
    # Receivers are registered via @receiver decorators below
    pass


_NOTICE_CHANGED = "changed"
_NOTICE_UPGRADED = "upgraded"


@receiver(pre_save, sender="accounts.User")
def _user_pre_save_password_notice(sender, instance, **kwargs):
    """
    Decide whether a password save is a real change or a hash upgrade.

    Skips:
    - Account creation (pk is None)
    - When _mail_skip_password_notice is set on the instance
    - Saves that do not touch the password field (update_fields)

    A real password change (change form, reset flow, admin) goes through
    set_password(), which stores the raw password on `_password` before the
    save, so the save is flagged "changed". When Django rewrites an outdated
    stored hash on login, check_password's setter calls set_password() and
    then clears `_password`, so the save is flagged "upgraded" only when the
    old hash is genuinely outdated.

    The flag is recomputed on every save and popped in post_save, so the
    same instance saved again (e.g. for last_login) never re-sends.
    """
    if instance.pk is None:
        # Account creation - skip
        return

    if getattr(instance, "_mail_skip_password_notice", False):
        # Explicitly skipped (e.g., welcome flow, password reset flow)
        return

    update_fields = kwargs.get("update_fields")
    if update_fields is not None and "password" not in update_fields:
        # This save does not touch the password
        instance._mail_password_notice = None
        return

    # Check if password hash changed
    try:
        old_instance = sender.objects.get(pk=instance.pk)
    except sender.DoesNotExist:
        return

    if old_instance.password == instance.password:
        # Hash unchanged - nothing to report
        instance._mail_password_notice = None
        return

    if getattr(instance, "_password", None) is not None:
        # set_password was called - a real password change
        instance._mail_password_notice = _NOTICE_CHANGED
        return

    # Hash changed without set_password: Django rewrote an outdated hash on
    # login. Only flag it as an upgrade when the stored hash is genuinely
    # outdated; anything else is treated as a real change (safe default).
    instance._mail_password_notice = (
        _NOTICE_UPGRADED if _hash_is_outdated(old_instance.password) else _NOTICE_CHANGED
    )


def _hash_is_outdated(encoded: str) -> bool:
    """True when the default hasher would rewrite the stored hash on login."""
    try:
        old_hasher = identify_hasher(encoded)
    except ValueError:
        # Unidentifiable hash - treat as a real change (safe default).
        return False

    default_hasher = get_hasher("default")
    if old_hasher.algorithm != default_hasher.algorithm:
        # Different algorithm, e.g. md5 stored while PBKDF2 is default.
        return True
    try:
        return default_hasher.must_update(encoded)
    except ValueError:
        # Default hasher cannot decode the old hash - outdated.
        return True


@receiver(post_save, sender="accounts.User")
def _user_post_save_password_notice(sender, instance, created, **kwargs):
    """
    Send the password-changed or security-upgraded notice after a password save.

    The notice is queued with club=None (no reply-to for users in multiple clubs).
    At most one notice per save: the flag is set in pre_save and popped here,
    so re-saving the same instance (e.g. update_last_login after login) sends
    nothing.
    """
    if created:
        # Account creation - no notice
        return

    # Pop the flag so a re-save of the same instance never re-sends.
    notice = getattr(instance, "_mail_password_notice", None)
    instance._mail_password_notice = None

    if not notice:
        # No password change detected
        return

    # Check if explicitly skipped
    if getattr(instance, "_mail_skip_password_notice", False):
        return

    if notice == _NOTICE_UPGRADED:
        subject, text, html = render_email(
            "security_upgraded",
            "security_upgraded",
            {
                "subject": subject_line(None, "your account security was upgraded"),
                "user": instance,
                "club": None,
            },
            None,
        )
        kind = "security_upgraded"
    else:
        subject, text, html = render_email(
            "password_changed",
            "password_changed",
            {
                "subject": subject_line(None, "your password was changed"),
                "user": instance,
                "club": None,
            },
            None,
        )
        kind = "password_changed"

    queue_email(
        kind=kind,
        to=instance.email,
        club=None,
        subject=subject,
        text=text,
        html=html,
        user=instance,
    )

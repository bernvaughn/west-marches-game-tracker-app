"""Site feedback tokens: create, revoke and authenticate. Only a hash is stored."""

import secrets

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import SiteFeedbackToken, SiteFeedbackTokenAudit
from .tokens import PREFIX_LEN, hash_secret

SECRET_PREFIX = "wmsf_"
DEFAULT_EXPIRY_DAYS = 90


def _audit(token, action, user=None, tool="", **metadata):
    return SiteFeedbackTokenAudit.objects.create(
        token=token, action=action, user=user, tool=tool, metadata=metadata
    )


def create_site_token(user, label, days=None):
    """Create a token for a site admin. Returns (token, secret)."""
    if not (user.is_active and user.is_superuser):
        raise PermissionError("Only a site admin can create a site feedback token.")
    if days is None:
        days = getattr(settings, "SITE_FEEDBACK_TOKEN_EXPIRY_DAYS", DEFAULT_EXPIRY_DAYS)
    secret = SECRET_PREFIX + secrets.token_urlsafe(32)
    expires_at = timezone.now() + timezone.timedelta(days=days)
    with transaction.atomic():
        token = SiteFeedbackToken.objects.create(
            label=label,
            created_by=user,
            token_hash=hash_secret(secret),
            token_prefix=secret[:PREFIX_LEN],
            expires_at=expires_at,
        )
        _audit(token, SiteFeedbackTokenAudit.Action.CREATE, user, expires_at=expires_at.isoformat())
    return token, secret


def revoke_site_token(token, user):
    """Revoke a token. A second call changes nothing."""
    with transaction.atomic():
        locked = SiteFeedbackToken.objects.select_for_update().get(pk=token.pk)
        if locked.revoked_at is not None:
            return locked
        locked.revoked_at = timezone.now()
        locked.revoked_by = user
        locked.save(update_fields=["revoked_at", "revoked_by"])
        _audit(locked, SiteFeedbackTokenAudit.Action.REVOKE, user)
    token.revoked_at, token.revoked_by = locked.revoked_at, locked.revoked_by
    return token


def authenticate_site_token(raw):
    """Return the live token for a raw secret, or None."""
    if not raw or not raw.startswith(SECRET_PREFIX):
        return None
    token = (
        SiteFeedbackToken.objects.select_related("created_by")
        .filter(token_hash=hash_secret(raw))
        .first()
    )
    if token is None:
        return None
    if token.is_expired:
        _audit(token, SiteFeedbackTokenAudit.Action.EXPIRE)
        return None
    if not token.is_live:
        return None
    now = timezone.now()
    SiteFeedbackToken.objects.filter(pk=token.pk).update(last_used_at=now)
    token.last_used_at = now
    return token


def audit_call(token, tool, **metadata):
    return _audit(token, SiteFeedbackTokenAudit.Action.CALL, tool=tool, **metadata)

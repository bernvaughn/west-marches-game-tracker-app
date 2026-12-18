from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import User
from agent_access.models import SiteFeedbackToken, SiteFeedbackTokenAudit
from agent_access.site_tokens import (
    audit_call,
    authenticate_site_token,
    create_site_token,
    revoke_site_token,
)
from agent_access.tokens import hash_secret

pytestmark = [pytest.mark.django_db, pytest.mark.story("A95")]


def actions(token):
    return set(token.audits.values_list("action", flat=True))


def test_create_stores_hash_only(site_admin):
    token, secret = create_site_token(site_admin, "dev agent")
    assert secret.startswith("wmsf_")
    assert token.token_hash == hash_secret(secret)
    assert secret not in token.token_hash
    assert token.token_prefix == secret[:10]
    assert str(token) == "dev agent"
    assert "create" in actions(token)


def test_default_expiry_is_90_days(site_admin):
    token, _ = create_site_token(site_admin, "t")
    delta = token.expires_at - timezone.now()
    assert timedelta(days=89, hours=23) < delta <= timedelta(days=90)


def test_custom_days(site_admin):
    token, _ = create_site_token(site_admin, "t", days=5)
    assert token.expires_at - timezone.now() < timedelta(days=5, seconds=1)


def test_non_superuser_cannot_create(club_admin):
    with pytest.raises(PermissionError):
        create_site_token(club_admin, "t")
    assert not SiteFeedbackToken.objects.exists()


def test_authenticate_live_token(site_admin):
    token, secret = create_site_token(site_admin, "t")
    assert authenticate_site_token(secret) == token
    token.refresh_from_db()
    assert token.last_used_at is not None


def test_authenticate_unknown_or_blank():
    assert authenticate_site_token("") is None
    assert authenticate_site_token("wmsf_nope") is None
    assert authenticate_site_token("wm_other") is None


def test_revoked_token_fails_and_second_revoke_is_noop(site_admin):
    token, secret = create_site_token(site_admin, "t")
    revoke_site_token(token, site_admin)
    first = token.revoked_at
    assert token.revoked_by == site_admin
    assert authenticate_site_token(secret) is None
    revoke_site_token(token, site_admin)
    token.refresh_from_db()
    assert token.revoked_at == first
    assert token.audits.filter(action="revoke").count() == 1


def test_expired_token_fails_and_writes_expire_row(site_admin):
    token, secret = create_site_token(site_admin, "t")
    SiteFeedbackToken.objects.filter(pk=token.pk).update(
        expires_at=timezone.now() - timedelta(seconds=1)
    )
    assert authenticate_site_token(secret) is None
    assert "expire" in actions(token)


def test_demoted_or_inactive_creator_fails(site_admin):
    token, secret = create_site_token(site_admin, "t")
    User.objects.filter(pk=site_admin.pk).update(is_superuser=False)
    assert authenticate_site_token(secret) is None
    User.objects.filter(pk=site_admin.pk).update(is_superuser=True, is_active=False)
    assert authenticate_site_token(secret) is None
    User.objects.filter(pk=site_admin.pk).update(is_active=True)
    assert authenticate_site_token(secret) == token


def test_audit_call(site_admin):
    token, _ = create_site_token(site_admin, "t")
    audit_call(token, "list_site_feedback", count=3)
    row = SiteFeedbackTokenAudit.objects.get(token=token, action="call")
    assert row.tool == "list_site_feedback"
    assert row.metadata == {"count": 3}

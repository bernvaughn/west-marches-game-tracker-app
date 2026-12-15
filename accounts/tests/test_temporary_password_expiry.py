import importlib
from datetime import timedelta

import pytest
from django.apps import apps
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, User
from accounts.passwords import (
    TEMPORARY_PASSWORD_TTL,
    get_or_create_member,
    set_temporary_password,
    temporary_password_expired,
)

pytestmark = pytest.mark.story("E13")

EXPIRED_TEXT = "This temporary password has expired"
BUTTON_TEXT = "Email me a new sign-in link"


@pytest.fixture(autouse=True)
def _private_cache(settings):
    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "temp-password-expiry",
        }
    }
    from django.core.cache import cache

    cache.clear()


def _temp_user(expires_at, email="temp@example.com"):
    return User.objects.create_user(
        email,
        password="pw",
        must_change_password=True,
        temporary_password_expires_at=expires_at,
    )


def _login(client, email="temp@example.com", password="pw"):
    return client.post(reverse("login"), {"username": email, "password": password})


def test_admin_add_sets_expiry(club):
    before = timezone.now()
    membership, temp = get_or_create_member(club, "new@example.com")
    assert temp
    delta = membership.user.temporary_password_expires_at - before
    assert TEMPORARY_PASSWORD_TTL <= delta < TEMPORARY_PASSWORD_TTL + timedelta(minutes=1)


def test_admin_reset_sets_expiry(db):
    user = User.objects.create_user("a@example.com", password="pw")
    before = timezone.now()
    set_temporary_password(user)
    user.refresh_from_db()
    assert user.must_change_password
    delta = user.temporary_password_expires_at - before
    assert TEMPORARY_PASSWORD_TTL <= delta < TEMPORARY_PASSWORD_TTL + timedelta(minutes=1)


def test_expiry_boundary(db):
    expires = timezone.now() + timedelta(days=7)
    user = _temp_user(expires)
    assert not temporary_password_expired(user, now=expires - timedelta(seconds=1))
    assert temporary_password_expired(user, now=expires)
    assert temporary_password_expired(user, now=expires + timedelta(seconds=1))


def test_login_works_just_before_expiry(client, db):
    _temp_user(timezone.now() + timedelta(seconds=30))
    resp = _login(client)
    assert resp.status_code == 302


def test_login_fails_at_expiry_with_message_and_button(client, db):
    _temp_user(timezone.now() - timedelta(seconds=1))
    resp = _login(client)
    assert resp.status_code == 200
    body = resp.content.decode()
    assert EXPIRED_TEXT in body
    assert BUTTON_TEXT in body
    assert reverse("mail_public:forgot_password") in body
    assert 'value="temp@example.com"' in body
    assert "_auth_user_id" not in client.session


def test_wrong_password_shows_normal_error(client, db):
    _temp_user(timezone.now() - timedelta(days=1))
    body = _login(client, password="nope").content.decode()
    assert EXPIRED_TEXT not in body
    assert BUTTON_TEXT not in body


def test_unknown_email_shows_normal_error(client, db):
    body = _login(client, email="nobody@example.com").content.decode()
    assert EXPIRED_TEXT not in body
    assert BUTTON_TEXT not in body


def test_chosen_password_never_expires(client, db):
    User.objects.create_user(
        "chosen@example.com",
        password="pw",
        must_change_password=False,
        temporary_password_expires_at=timezone.now() - timedelta(days=30),
    )
    assert _login(client, email="chosen@example.com").status_code == 302


def test_null_expiry_means_no_expiry(client, db):
    _temp_user(None)
    assert _login(client).status_code == 302


def test_middleware_signs_out_expired_user(client, db):
    user = _temp_user(timezone.now() + timedelta(days=1))
    client.force_login(user)
    assert client.get(reverse("password_change")).status_code == 200
    User.objects.filter(pk=user.pk).update(
        temporary_password_expires_at=timezone.now() - timedelta(seconds=1)
    )
    resp = client.get(reverse("password_change"))
    assert resp.status_code == 302
    assert resp["Location"] == reverse("login")
    assert "_auth_user_id" not in client.session
    assert client.get(reverse("password_change")).status_code == 302


def test_middleware_leaves_unexpired_user_alone(client, db):
    user = _temp_user(timezone.now() + timedelta(days=1))
    client.force_login(user)
    assert client.get(reverse("home")).status_code == 302
    assert client.get(reverse("password_change")).status_code == 200


def test_migration_backfill(db):
    migration = importlib.import_module(
        "accounts.migrations.0014_user_temporary_password_expires_at"
    )
    flagged = User.objects.create_user("f@example.com", password="pw", must_change_password=True)
    chosen = User.objects.create_user("c@example.com", password="pw")
    before = timezone.now()
    migration.backfill_expiry(apps, None)
    flagged.refresh_from_db()
    chosen.refresh_from_db()
    delta = flagged.temporary_password_expires_at - before
    assert timedelta(days=7) <= delta < timedelta(days=7, minutes=1)
    assert chosen.temporary_password_expires_at is None


def test_club_create_user_gets_expiry(db):
    club = Club.objects.create(name="X", slug="x")
    membership, _temp = get_or_create_member(club, "admin@example.com", is_club_admin=True)
    assert membership.user.temporary_password_expires_at is not None

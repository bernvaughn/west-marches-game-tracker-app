"""Tests for the new sign-in link flow (E13)."""

from datetime import timedelta

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club
from mail.models import DoNotEmail, EmailMessage, OneTimeToken
from mail.sign_in_links import NO_EMAIL_MESSAGE
from mail.tokens import issue, peek

pytestmark = [pytest.mark.story("E13"), pytest.mark.django_db]

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "sign-in-link-tests",
    }
}


@pytest.fixture(autouse=True)
def email_on(settings):
    settings.MAIL_ENABLED = True


@pytest.fixture
def new_user(django_user_model):
    user = django_user_model.objects.create_user("new@example.com", password="Temp12345!")
    user.must_change_password = True
    user.save(update_fields=["must_change_password"])
    return user


@pytest.fixture
def set_user(django_user_model):
    return django_user_model.objects.create_user("set@example.com", password="Pass12345!")


def _forgot(client, email):
    return client.post(reverse("mail_public:forgot_password"), {"email": email})


def _new_link(client, token):
    return client.post(reverse("mail_public:welcome_new_link", args=[token]))


def _mails(kind):
    return EmailMessage.objects.filter(kind=kind)


def test_forgot_password_never_set_sends_sign_in_link(client, new_user):
    response = _forgot(client, new_user.email)
    assert response.status_code == 200
    assert _mails("welcome").filter(to_address=new_user.email).count() == 1
    assert not _mails("password_reset").exists()
    token = OneTimeToken.objects.get(user=new_user, purpose="welcome")
    assert timedelta(days=6, hours=23) < token.expires_at - timezone.now() <= timedelta(days=7)


def test_forgot_password_set_account_sends_reset_link(client, set_user):
    _forgot(client, set_user.email)
    assert _mails("password_reset").filter(to_address=set_user.email).count() == 1
    assert not _mails("welcome").exists()


def test_forgot_password_text_is_same_for_all(client, new_user, set_user):
    texts = {
        _forgot(client, e).content.decode().split('alert-success">')[1].split("</div>")[0]
        for e in (new_user.email, set_user.email, "nobody@example.com")
    }
    assert len(texts) == 1


def test_expired_link_button_known_unknown_used(client, new_user):
    known = issue("welcome", new_user)
    used = issue("welcome", new_user)
    OneTimeToken.objects.filter(user=new_user).update(used_at=timezone.now())
    bodies = []
    r = _new_link(client, known)
    bodies.append(r.content.decode())
    assert _mails("welcome").count() == 1
    r = _new_link(client, "unknown-token")
    bodies.append(r.content.decode())
    assert _mails("welcome").count() == 1
    r = _new_link(client, used)
    bodies.append(r.content.decode())
    # a used token of a never-set account is a known row: it sends too
    assert _mails("welcome").count() == 2
    assert all("we have emailed a new sign-in link" in b for b in bodies)


def test_expired_link_for_set_account_sends_nothing(client, set_user):
    raw = issue("welcome", set_user)
    OneTimeToken.objects.update(used_at=timezone.now())
    response = _new_link(client, raw)
    assert "we have emailed a new sign-in link" in response.content.decode()
    assert not _mails("welcome").exists()


def test_invalid_page_has_button(client):
    response = client.get(reverse("mail_public:welcome_set_password", args=["nope"]))
    assert "Email me a new sign-in link" in response.content.decode()


def test_new_link_revokes_older_links_in_every_club(client, new_user):
    club = Club.objects.create(name="Other", slug="other")
    old_club = issue("welcome", new_user, club=club)
    old_none = issue("welcome", new_user)
    _forgot(client, new_user.email)
    assert peek(old_club, "welcome") is None
    assert peek(old_none, "welcome") is None
    assert OneTimeToken.objects.filter(user=new_user, used_at__isnull=True).count() == 1


def test_new_link_valid_before_7_days_invalid_at_7_days(client, new_user):
    _forgot(client, new_user.email)
    row = OneTimeToken.objects.get(user=new_user, used_at__isnull=True)
    # Reach the raw token through the queued email link
    mail = _mails("welcome").get()
    raw = mail.payload.text.split("/mail/welcome/")[1].split("/")[0]
    now = timezone.now()
    row.expires_at = now + timedelta(seconds=1)
    row.save(update_fields=["expires_at"])
    url = reverse("mail_public:welcome_set_password", args=[raw])
    assert "Set password and sign in" in client.get(url).content.decode()
    row.expires_at = now - timedelta(seconds=1)
    row.save(update_fields=["expires_at"])
    assert "Invalid or expired link" in client.get(url).content.decode()


def test_set_password_page_without_club(client, new_user):
    raw = issue("welcome", new_user)
    content = client.get(reverse("mail_public:welcome_set_password", args=[raw])).content.decode()
    assert "Welcome to " not in content
    assert "Set a password to sign in." in content


def test_forgot_rate_limits(client, set_user):
    with override_settings(CACHES=CACHES):
        cache.clear()
        for _ in range(3):
            assert _forgot(client, set_user.email).status_code == 200
        assert _forgot(client, set_user.email).status_code == 429
        cache.clear()
        for i in range(10):
            assert _forgot(client, f"u{i}@example.com").status_code == 200
        assert _forgot(client, "other@example.com").status_code == 429
        cache.clear()


def test_new_link_rate_limits(client, new_user):
    raw = issue("welcome", new_user)
    with override_settings(CACHES=CACHES):
        cache.clear()
        for _ in range(3):
            assert _new_link(client, raw).status_code == 200
        assert _new_link(client, raw).status_code == 429
        cache.clear()
        for i in range(10):
            assert _new_link(client, f"tok{i}").status_code == 200
        assert _new_link(client, "tok-x").status_code == 429
        cache.clear()


def test_email_off_shows_ask_admin(client, new_user, settings):
    settings.MAIL_ENABLED = False
    raw = issue("welcome", new_user)
    assert NO_EMAIL_MESSAGE in _forgot(client, new_user.email).content.decode()
    assert NO_EMAIL_MESSAGE in _new_link(client, raw).content.decode()
    assert not EmailMessage.objects.exists()


def test_suppressed_address_stays_neutral(client, new_user):
    DoNotEmail.objects.create(address=new_user.email, reason="manual")
    raw = issue("welcome", new_user)
    assert NO_EMAIL_MESSAGE not in _forgot(client, new_user.email).content.decode()
    assert NO_EMAIL_MESSAGE not in _new_link(client, raw).content.decode()
    assert not EmailMessage.objects.exists()


@pytest.mark.story("U959")
def test_new_link_for_suppressed_owner_is_neutral_and_sends_nothing(client, new_user):
    DoNotEmail.objects.create(address=new_user.email, reason="manual")
    token = issue("welcome", new_user)
    response = _new_link(client, token)
    assert "we have emailed a new sign-in link" in response.content.decode()
    assert not _mails("welcome").exists()

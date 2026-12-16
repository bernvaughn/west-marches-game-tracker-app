"""Tests for the replaced auth URLs."""

import pytest
from django.core import mail
from django.test import override_settings
from django.urls import reverse

# Cache settings with a unique location per test group so counters don't leak.
ADMIN_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "admin-login-tests",
    }
}


@pytest.mark.django_db
@override_settings(CACHES=ADMIN_CACHE_SETTINGS)
def test_password_reset_urls_return_404(client):
    """Built-in password reset URLs are gone: GET and POST return 404."""
    for url in (
        "/accounts/password_reset/",
        "/accounts/password_reset/done/",
        "/accounts/reset/x/y/",
        "/accounts/reset/done/",
    ):
        resp = client.get(url)
        assert resp.status_code == 404, f"GET {url} returned {resp.status_code}"
        resp = client.post(url)
        assert resp.status_code == 404, f"POST {url} returned {resp.status_code}"


@pytest.mark.django_db
@override_settings(CACHES=ADMIN_CACHE_SETTINGS)
def test_password_reset_urls_send_no_mail(client):
    """POSTing to removed password reset URLs sends no mail."""
    mail.outbox.clear()
    client.post("/accounts/password_reset/", {"email": "test@example.com"})
    assert len(mail.outbox) == 0


@pytest.mark.django_db
@override_settings(CACHES=ADMIN_CACHE_SETTINGS)
def test_logout_and_password_change_done_resolve(client):
    """``logout`` and ``password_change_done`` still resolve to the old paths."""
    assert reverse("logout") == "/accounts/logout/"
    assert reverse("password_change_done") == "/accounts/password_change/done/"


@pytest.mark.django_db
@override_settings(CACHES=ADMIN_CACHE_SETTINGS)
@pytest.mark.django_db
def test_logout_post_logs_out(client, player, login):
    """POST to logout logs the user out."""
    client = login(player)
    resp = client.post(reverse("logout"))
    assert resp.status_code == 200
    # The logout view renders the logged_out template (200), not a redirect.
    # Verify the session is cleared by accessing a protected page.
    resp = client.get("/")
    assert "public/landing.html" in [t.name for t in resp.templates]


@pytest.mark.django_db
@override_settings(CACHES=ADMIN_CACHE_SETTINGS)
def test_logout_get_returns_405(client):
    """GET to logout returns 405 Method Not Allowed."""
    resp = client.get(reverse("logout"))
    assert resp.status_code == 405


@pytest.mark.django_db
@override_settings(CACHES=ADMIN_CACHE_SETTINGS)
@pytest.mark.django_db
def test_mail_forgot_returns_200(client):
    """The custom /mail/forgot/ page still renders."""
    resp = client.get(reverse("mail_public:forgot_password"))
    assert resp.status_code == 200

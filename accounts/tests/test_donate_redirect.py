"""Tests for the donate view redirect behavior."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import SiteSettings


@pytest.mark.django_db
def test_donate_same_site_redirects(player, club, login):
    """Same-site donate_url should redirect to that URL."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = "https://testserver/donate-page"
    site_settings.save()

    client = login(player)
    response = client.get(reverse("donate"), follow=False)

    assert response.status_code == 302
    assert response["Location"] == "https://testserver/donate-page"


@pytest.mark.django_db
def test_donate_external_url_falls_back_to_home(player, club, login):
    """External donate_url should fall back to home."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = "https://evil.com/steal-credentials"
    site_settings.save()

    client = login(player)
    response = client.get(reverse("donate"), follow=False)

    assert response.status_code == 302
    assert response["Location"] == reverse("home")


@pytest.mark.django_db
def test_donate_unset_falls_back_to_home(player, club, login):
    """Unset donate_url should fall back to home."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = ""
    site_settings.save()

    client = login(player)
    response = client.get(reverse("donate"), follow=False)

    assert response.status_code == 302
    assert response["Location"] == reverse("home")


@pytest.mark.django_db
def test_donate_different_domain_falls_back_to_home(player, club, login):
    """Donate URL with different domain should fall back to home."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = "https://other.example.com/donate"
    site_settings.save()

    client = login(player)
    response = client.get(reverse("donate"), follow=False)

    assert response.status_code == 302
    assert response["Location"] == reverse("home")


@pytest.mark.django_db
def test_donate_http_url_falls_back_to_home(player, club, login):
    """HTTP (non-HTTPS) donate_url should fall back to home."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = "http://testserver/donate"
    site_settings.save()

    client = login(player)
    response = client.get(reverse("donate"), follow=False)

    assert response.status_code == 302
    assert response["Location"] == reverse("home")


@pytest.mark.django_db
def test_has_donate_url_same_site(player, club):
    """has_donate_url should return True for same-site URLs."""
    from accounts.apps import has_donate_url

    site_settings = SiteSettings.load()
    site_settings.donate_url = "https://testserver/donate-page"
    site_settings.save()

    # Create a mock request object with user
    class MockRequest:
        user = player

    request = MockRequest()
    assert has_donate_url(request) is True


@pytest.mark.django_db
def test_has_donate_url_external(player, club):
    """has_donate_url should return False for external URLs."""
    from accounts.apps import has_donate_url

    site_settings = SiteSettings.load()
    site_settings.donate_url = "https://evil.com/steal"
    site_settings.save()

    class MockRequest:
        user = player

    request = MockRequest()
    assert has_donate_url(request) is False


@pytest.mark.django_db
def test_has_donate_url_unset(player, club):
    """has_donate_url should return False when unset."""
    from accounts.apps import has_donate_url

    site_settings = SiteSettings.load()
    site_settings.donate_url = ""
    site_settings.save()

    class MockRequest:
        user = player

    request = MockRequest()
    assert has_donate_url(request) is False


@pytest.mark.django_db
def test_context_processor_donate_url_same_site(player, club, login):
    """Context processor should provide donate_url for same-site URLs."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = "https://testserver/donate-page"
    site_settings.save()

    client = login(player)
    response = client.get(reverse("home"))
    assert "donate_url" in response.context
    assert response.context["donate_url"] == "https://testserver/donate-page"


@pytest.mark.django_db
def test_context_processor_donate_url_external(player, club, login):
    """Context processor should not provide donate_url for external URLs."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = "https://evil.com/steal"
    site_settings.save()

    client = login(player)
    response = client.get(reverse("home"))
    assert "donate_url" in response.context
    assert response.context["donate_url"] == ""


@pytest.mark.django_db
def test_context_processor_donate_url_unset(player, club, login):
    """Context processor should not provide donate_url when unset."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = ""
    site_settings.save()

    client = login(player)
    response = client.get(reverse("home"))
    assert "donate_url" in response.context
    assert response.context["donate_url"] == ""


@pytest.mark.django_db
def test_donate_link_in_templates_same_site(player, club, login):
    """Donate link should appear in side menu for same-site URLs."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = "https://testserver/donate-page"
    site_settings.save()

    client = login(player)
    response = client.get(reverse("home"))
    html = response.content.decode()
    assert 'href="https://testserver/donate-page"' in html
    # Side menu uses wm-menu-link class, not donate class
    assert 'class="wm-menu-link"' in html


@pytest.mark.django_db
def test_donate_link_in_templates_external(player, club, login):
    """Donate link should not appear in side menu for external URLs."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = "https://evil.com/steal"
    site_settings.save()

    client = login(player)
    response = client.get(reverse("home"))
    html = response.content.decode()
    assert 'href="https://evil.com/steal"' not in html


@pytest.mark.django_db
def test_donate_link_in_templates_unset(player, club, login):
    """Donate link should not appear in side menu when unset."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = ""
    site_settings.save()

    client = login(player)
    response = client.get(reverse("home"))
    html = response.content.decode()
    # No donate link should be present
    assert 'class="wm-menu-group-account"' not in html


@pytest.mark.django_db
def test_side_menu_donate_link_same_site(player, club, login):
    """Side menu should show donate link for same-site URLs."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = "https://testserver/donate-page"
    site_settings.save()

    client = login(player)
    response = client.get(reverse("home"))
    html = response.content.decode()
    assert 'href="https://testserver/donate-page"' in html
    assert "Donate" in html


@pytest.mark.django_db
def test_side_menu_donate_link_external(player, club, login):
    """Side menu should not show donate link for external URLs."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = "https://evil.com/steal"
    site_settings.save()

    client = login(player)
    response = client.get(reverse("home"))
    html = response.content.decode()
    # The side menu uses the same donate_url context variable
    assert 'href="https://evil.com/steal"' not in html


@pytest.mark.django_db
def test_login_page_donate_link_same_site(player, club):
    """Login page should show donate link for same-site URLs (public page)."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = "https://testserver/donate-page"
    site_settings.save()

    client = Client()
    response = client.get(reverse("login"))
    html = response.content.decode()
    assert 'href="https://testserver/donate-page"' in html


@pytest.mark.django_db
def test_login_page_donate_link_external(player, club):
    """Login page should not show donate link for external URLs (public page)."""
    site_settings = SiteSettings.load()
    site_settings.donate_url = "https://evil.com/steal"
    site_settings.save()

    client = Client()
    response = client.get(reverse("login"))
    html = response.content.decode()
    assert 'href="https://evil.com/steal"' not in html

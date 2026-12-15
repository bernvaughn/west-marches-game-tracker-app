import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, override_settings
from django.urls import reverse

from accounts.views.core import home

pytestmark = [pytest.mark.story("U374"), pytest.mark.django_db]


def _templates(resp):
    return [t.name for t in resp.templates]


def test_anonymous_visitor_sees_landing(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "public/landing.html" in _templates(resp)
    body = resp.content.decode()
    assert "https://demo.downtimemarket.com" in body
    assert reverse("plans") in body
    assert reverse("login") in body


@override_settings(DEMO_SITE_URL="https://demo.example.test")
def test_demo_link_follows_setting(client):
    assert "https://demo.example.test" in client.get("/").content.decode()


def test_signed_in_person_sees_clubs(login, player, club):
    resp = login(player).get("/")
    assert "home.html" in _templates(resp)
    assert club.name in resp.content.decode()


def test_both_responses_are_private(client, login, player):
    for resp in (client.get("/"), login(player).get("/")):
        assert resp["Cache-Control"] == "private, no-store"
        assert "Cookie" in resp["Vary"]


@override_settings(DEMO_MODE=True)
def test_demo_mode_anonymous_redirects_to_login():
    request = RequestFactory().get("/")
    request.user = AnonymousUser()
    resp = home(request)
    assert resp.status_code == 302
    assert resp["Location"].startswith(reverse("login"))

from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, override_settings
from django.urls import reverse

from accounts.views.core import home
from scripts.landing_screenshots import MAX_BYTES, SHOTS

ROOT = Path(__file__).resolve().parent.parent.parent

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


class _Images(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            self.images.append(dict(attrs))


def _landing_images(client):
    body = client.get("/").content.decode()
    parser = _Images()
    parser.feed(body)
    return body, [i for i in parser.images if "img/landing/" in i.get("src", "")]


@pytest.mark.story("U554")
def test_landing_explains_open_table_play_and_keeps_buttons(client):
    body = client.get("/").content.decode()
    assert (
        "Many players share one world, and each session is a new group drawn from the club." in body
    )
    for text in ("Try the demo", "See the plans", "Log in"):
        assert text in body


@pytest.mark.story("U554")
def test_landing_has_three_described_images(client):
    _, images = _landing_images(client)
    assert len(images) == 3
    for img in images:
        assert img.get("alt", "").strip()
        assert img.get("width") == "1280"
        assert img.get("height") == "800"
        assert img.get("loading") == "lazy"


@pytest.mark.story("U554")
def test_landing_image_files_are_small_webp_and_used(client):
    body, _ = _landing_images(client)
    for name, _url, _args in SHOTS:
        data = (ROOT / "static" / "img" / "landing" / name).read_bytes()
        assert data[:4] == b"RIFF"
        assert data[8:12] == b"WEBP"
        assert len(data) < MAX_BYTES
        assert name in body

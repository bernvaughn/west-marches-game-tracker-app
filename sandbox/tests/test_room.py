"""The demo has-room answer and the join page button (story U588)."""

import uuid
from unittest.mock import MagicMock, patch

import httpx
import pytest
from django.core.cache import cache
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts import invites
from accounts.models import Club, JoinRequest, Membership, User
from sandbox import room
from sandbox.models import DemoSandbox

DEMO_URL = "https://demo.example.test"
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "demo-room-tests",
    }
}
URL = "/demo/room.json"

pytestmark = pytest.mark.story("U588")


def _sandbox(slot=1, claimed=False, ended=False):
    tag = uuid.uuid4().hex[:8]
    club = Club.objects.create(name=f"Demo {tag}", slug=f"demo-{tag}")
    visitor = User.objects.create_user(f"v{tag}@example.com", password="pw", display_name="V")
    Membership.objects.create(user=visitor, club=club)
    now = timezone.now()
    return DemoSandbox.objects.create(
        slot=slot,
        club=club,
        visitor=visitor,
        claimed_at=now if claimed else None,
        ended_at=now if ended else None,
        last_seen_at=now,
    )


@pytest.fixture
def demo():
    with override_settings(DEMO_MODE=True):
        yield


@pytest.fixture
def main_cache():
    with override_settings(CACHES=CACHES, DEMO_SITE_URL=DEMO_URL):
        cache.clear()
        yield
        cache.clear()


def _response(payload=None, status=200, bad_json=False):
    response = httpx.Response(
        status,
        request=httpx.Request("GET", DEMO_URL + URL),
        content=b"nope" if bad_json else None,
        json=None if bad_json else payload,
    )
    return response


# --- demo side ---


@pytest.mark.django_db
def test_spare_gives_true(client, demo):
    _sandbox()
    response = client.get(URL)
    assert response.status_code == 200
    assert response.json() == {"has_room": True}


@pytest.mark.django_db
def test_no_spare_gives_false(client, demo):
    assert client.get(URL).json() == {"has_room": False}
    _sandbox(slot=1, claimed=True)
    _sandbox(slot=2, claimed=True, ended=True)
    assert client.get(URL).json() == {"has_room": False}


@pytest.mark.django_db
def test_demo_off_is_404(client):
    _sandbox()
    assert client.get(URL).status_code == 404


@pytest.mark.django_db
def test_post_is_405(client, demo):
    assert client.post(URL).status_code == 405


@pytest.mark.django_db
def test_anonymous_no_cookie_cached(client, demo):
    _sandbox()
    response = client.get(URL)
    assert response.status_code == 200
    assert response["Cache-Control"] == "public, max-age=30"
    assert not response.cookies
    assert not client.session.items()


# --- main side ---


def test_fetch_true(main_cache):
    with patch("sandbox.room.httpx.get", return_value=_response({"has_room": True})) as get:
        assert room.demo_has_room() is True
    get.assert_called_once_with(DEMO_URL + URL, timeout=1.5)


def test_answer_is_cached(main_cache):
    with patch("sandbox.room.httpx.get", return_value=_response({"has_room": True})) as get:
        with patch.object(room.cache, "set", wraps=room.cache.set) as spy:
            assert room.demo_has_room() is True
            assert room.demo_has_room() is True
    assert get.call_count == 1
    assert spy.call_args.args[2] == 60


@pytest.mark.parametrize(
    "result",
    [
        httpx.ConnectError("down"),
        _response({"has_room": True}, status=500),
        _response(bad_json=True),
    ],
)
def test_failure_is_false_and_cached(main_cache, result):
    kwargs = {"side_effect": result} if isinstance(result, Exception) else {"return_value": result}
    with patch("sandbox.room.httpx.get", **kwargs) as get:
        assert room.demo_has_room() is False
        assert room.demo_has_room() is False
    assert get.call_count == 1


def test_demo_mode_makes_no_request(main_cache, demo):
    with patch("sandbox.room.httpx.get", MagicMock()) as get:
        assert room.demo_has_room() is False
    get.assert_not_called()


# --- page and banner ---


def _waiting_page(club, club_admin):
    link = invites.create_link(club, created_by=club_admin)
    joiner = User.objects.create_user("joiner@example.com", password="pw", display_name="J")
    JoinRequest.objects.create(club=club, user=joiner, link=link, source=JoinRequest.Source.LINK)
    client = Client()
    client.force_login(joiner)
    return client.get(reverse("join", args=[link.token]))


@pytest.mark.django_db
@override_settings(DEMO_SITE_URL=DEMO_URL)
def test_waiting_page_shows_button(club, club_admin):
    with patch("sandbox.room.demo_has_room", return_value=True):
        html = _waiting_page(club, club_admin).content.decode()
    assert "Try the demo while you wait" in html
    assert 'href="https://demo.example.test/demo/"' in html
    assert 'target="_blank"' in html
    assert 'rel="noopener"' in html
    assert "Nothing you do there moves to the club." in html


@pytest.mark.django_db
@override_settings(DEMO_SITE_URL=DEMO_URL)
def test_waiting_page_hides_button(club, club_admin):
    with patch("sandbox.room.demo_has_room", return_value=False):
        html = _waiting_page(club, club_admin).content.decode()
    assert "Your request is waiting" in html
    assert "Try the demo while you wait" not in html
    assert "Nothing you do there" not in html


@pytest.mark.django_db
def test_banner_says_not_part_of_any_club(client, demo):
    sandbox = _sandbox(claimed=True)
    client.force_login(sandbox.visitor)
    html = client.get("/", follow=True).content.decode()
    assert "The demo is not part of any club." in html

from unittest import mock

import pytest
from django.core.exceptions import PermissionDenied, SuspiciousOperation
from django.db import OperationalError
from django.http import HttpResponse
from django.test import Client, RequestFactory
from django.urls import path, reverse
from django.views.defaults import server_error

from accounts.models import Membership, User
from config import urls as root_urls
from player_characters.models import Character

FORBIDDEN_TEXT = "This page is for someone else, such as another player or a game master."


def _raise(exc):
    def view(request):
        raise exc

    return view


def _raise_club(exc):
    def view(request, club_slug):
        raise exc

    return view


def _ok(request):
    return HttpResponse("ok")


urlpatterns = [
    path("test-errors/400/", _raise(SuspiciousOperation("bad"))),
    path("test-errors/403/", _raise(PermissionDenied())),
    path("c/<slug:club_slug>/test-errors/403/", _raise_club(PermissionDenied())),
    path("test-errors/500/", _raise(RuntimeError("boom"))),
    path("test-errors/post/", _ok),
] + root_urls.urlpatterns

pytestmark = [
    pytest.mark.story("U444"),
    pytest.mark.urls("config.tests.test_error_pages"),
    pytest.mark.django_db,
]

CASES = [
    ("/test-errors/400/", 400, "400.html", "That request did not make sense."),
    (
        "/test-errors/403/",
        403,
        "403.html",
        "This page is for someone else, such as another player or a game master.",
    ),
    ("/no-such-page-xyz/", 404, "404.html", "We could not find that page."),
]
SERVER_TEXT = "Something broke on our side. Try again in a minute."


@pytest.mark.parametrize(("url", "status", "template", "text"), CASES)
def test_error_page_renders_with_home_link(client, settings, url, status, template, text):
    settings.DEBUG = False
    response = client.get(url)
    assert response.status_code == status
    assert template in [t.name for t in response.templates]
    body = response.content.decode()
    assert text in body
    assert 'href="/"' in body


def test_csrf_failure_uses_themed_page(settings):
    settings.DEBUG = False
    client = Client(enforce_csrf_checks=True)
    response = client.post("/test-errors/post/")
    assert response.status_code == 403
    assert "403_csrf.html" in [t.name for t in response.templates]
    body = response.content.decode()
    assert "This form expired." in body
    assert 'href="/"' in body


def test_500_through_client(settings):
    settings.DEBUG = False
    client = Client(raise_request_exception=False)
    response = client.get("/test-errors/500/")
    assert response.status_code == 500
    body = response.content.decode()
    assert SERVER_TEXT in body
    assert 'href="/"' in body


def test_500_renders_without_database(django_assert_num_queries):
    request = RequestFactory().get("/")
    with (
        django_assert_num_queries(0),
        mock.patch(
            "django.db.backends.base.base.BaseDatabaseWrapper.cursor",
            side_effect=OperationalError,
        ),
    ):
        response = server_error(request)
    assert response.status_code == 500
    body = response.content.decode()
    assert SERVER_TEXT in body
    assert 'href="/"' in body
    assert "bootstrap.min.css" in body


@pytest.mark.story("U990")
def test_403_signed_out_shows_home_and_sign_in(client, settings):
    settings.DEBUG = False
    response = client.get("/test-errors/403/")
    assert response.status_code == 403
    body = response.content.decode()
    assert FORBIDDEN_TEXT in body
    assert 'href="/"' in body
    expected = f"{reverse('login')}?next=/test-errors/403/"
    assert f'href="{expected}"' in body
    assert "ask your game master" not in body
    assert "Switch character" not in body


@pytest.mark.story("U990")
def test_403_signed_in_without_club_shows_ask_gm(client, settings, login):
    settings.DEBUG = False
    user = User.objects.create_user("nobody@example.com", password="pw", display_name="Nobody")
    response = login(user).get("/test-errors/403/")
    assert response.status_code == 403
    body = response.content.decode()
    assert FORBIDDEN_TEXT in body
    assert 'href="/"' in body
    assert f'href="{reverse("login")}' not in body
    assert "Switch character" not in body
    assert "If you think you need this page, ask your game master." in body


@pytest.mark.story("U990")
def test_403_club_player_with_two_characters_can_switch(
    client, settings, club, player, character, login
):
    settings.DEBUG = False
    membership = Membership.objects.get(user=player, club=club)
    other = Character.objects.create(club=club, owner=membership, name="Brin")
    response = login(player).get(f"/c/{club.slug}/test-errors/403/")
    assert response.status_code == 403
    body = response.content.decode()
    assert FORBIDDEN_TEXT in body
    assert 'href="/"' in body
    assert "Switch character" in body
    assert f'action="{reverse("characters:select", args=[club.slug])}"' in body
    assert f'name="character" value="{other.pk}"' in body
    assert f'name="next" value="/c/{club.slug}/test-errors/403/"' in body
    assert "If you think you need this page, ask your game master." in body
    assert f'href="{reverse("login")}' not in body


@pytest.mark.story("U990")
def test_403_club_player_with_one_character_no_switch(
    client, settings, club, player, character, login
):
    settings.DEBUG = False
    response = login(player).get(f"/c/{club.slug}/test-errors/403/")
    assert response.status_code == 403
    body = response.content.decode()
    assert FORBIDDEN_TEXT in body
    assert 'href="/"' in body
    assert "Switch character" not in body
    assert "If you think you need this page, ask your game master." in body


@pytest.mark.story("U990")
def test_403_switch_character_form_posts(client, settings, club, player, character, login):
    settings.DEBUG = False
    membership = Membership.objects.get(user=player, club=club)
    other = Character.objects.create(club=club, owner=membership, name="Brin")
    client = login(player)
    target = reverse("characters:select", args=[club.slug])
    response = client.post(
        target, {"character": other.pk, "next": f"/c/{club.slug}/test-errors/403/"}
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/c/{club.slug}/test-errors/403/")

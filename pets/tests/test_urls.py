"""Tests that every pets URL name is registered, reverses and refuses outsiders (U278, U280)."""

import pytest
from django.test import Client
from django.urls import NoReverseMatch, reverse

from pets.tests.url_names import EXPECTED_NAMES, NAME_ARGS
from pets.urls import urlpatterns

pytestmark = [pytest.mark.django_db, pytest.mark.story("U278")]


def test_all_thirteen_names_registered():
    """The design table has 13 names and urlpatterns matches it exactly."""
    assert len([p for p in urlpatterns if p.name]) == 13
    assert {p.name for p in urlpatterns if p.name} == set(EXPECTED_NAMES)


def test_every_name_reverses(club):
    """Every name reverses with club_slug and pet_id where applicable."""
    for name in EXPECTED_NAMES:
        args = [club.slug, *NAME_ARGS[name]]
        try:
            reverse(f"pets:{name}", args=args)
        except NoReverseMatch as exc:
            raise AssertionError(f"pets:{name} did not reverse: {exc}") from exc


def test_built_views_refuse_players(club, player, login):
    """manage, create and copy are built: a player gets 403, not 'Not built yet'."""
    client = login(player)
    for name, args in (("manage", []), ("create", []), ("copy", [1])):
        url = reverse(f"pets:{name}", args=[club.slug, *args])
        response = client.get(url)
        assert response.status_code == 403, f"{name}: {response.status_code}"
        assert "Not built yet" not in response.content.decode()


def test_anonymous_redirects_to_login(club):
    """An anonymous request redirects to login."""
    client = Client()
    login_url = reverse("login")
    for name in EXPECTED_NAMES:
        url = reverse(f"pets:{name}", args=[club.slug, *NAME_ARGS[name]])
        response = client.get(url)
        assert response.status_code == 302, f"{name}: {response.status_code}"
        assert response.url.startswith(login_url)


def test_other_club_refused(club, login):
    """A user who is not a member of the club is refused."""
    from accounts.models import User

    user = User.objects.create_user("outsider@example.com", password="pw", display_name="Outsider")
    client = login(user)
    for name in EXPECTED_NAMES:
        url = reverse(f"pets:{name}", args=[club.slug, *NAME_ARGS[name]])
        response = client.get(url)
        assert response.status_code == 404, f"{name}: {response.status_code}"

"""Club settings: suggested starting level and the switch that requires it."""

import pytest
from django.urls import reverse

from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U623"), pytest.mark.story("U624")]


def _url(club):
    return reverse("accounts:club_settings", args=[club.slug])


def _post(client, club, **data):
    return client.post(_url(club), {"form": "starting_level", **data})


def test_defaults_are_level_one_and_not_required(club):
    assert club.starting_level == 1
    assert club.require_starting_level is False


def test_card_is_shown_to_admin(club, club_admin, login):
    html = login(club_admin).get(_url(club)).content.decode()
    assert 'id="starting-level"' in html
    assert "Suggested starting level" in html
    assert "Require this level for new characters" in html


def test_admin_saves_both_values(club, club_admin, login):
    response = _post(login(club_admin), club, starting_level="5", require_starting_level="on")
    assert response.status_code == 302
    assert response.url.endswith("#starting-level")
    club.refresh_from_db()
    assert club.starting_level == 5
    assert club.require_starting_level is True


def test_admin_can_switch_the_requirement_off(club, club_admin, login):
    club.starting_level = 4
    club.require_starting_level = True
    club.save()
    _post(login(club_admin), club, starting_level="4")
    club.refresh_from_db()
    assert club.require_starting_level is False


@pytest.mark.parametrize("value", ["0", "21", "abc", ""])
def test_bad_level_is_refused(club, club_admin, login, value):
    response = _post(login(club_admin), club, starting_level=value)
    assert response.status_code == 200
    club.refresh_from_db()
    assert club.starting_level == 1


def test_player_cannot_save(club, player, login):
    response = _post(login(player), club, starting_level="9")
    assert response.status_code in (302, 403)
    club.refresh_from_db()
    assert club.starting_level == 1


def test_saving_does_not_change_existing_characters(club, club_admin, character, login):
    character.level = 7
    character.save()
    _post(login(club_admin), club, starting_level="3", require_starting_level="on")
    character.refresh_from_db()
    assert character.level == 7
    assert Character.objects.count() == 1

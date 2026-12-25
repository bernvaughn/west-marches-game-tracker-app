"""The "Wear ..." box at the end of guided set-up."""

import pytest
from django.urls import reverse

from character_ac.models import WornItem
from character_ac.tests.factories import give, make_armor, make_shield, set_method
from character_build import numbers

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1518")]
LABEL = "Wear Chain Mail and Shield"


@pytest.fixture
def ready(character):
    character.setup_open = True
    character.char_class = "Fighter"
    character.species = "Human"
    character.background = "Acolyte"
    character.save()
    return character


@pytest.fixture
def gear(club, ready):
    set_method(ready, "worked")
    give(ready, make_armor(club, "Chain Mail", 16, "none"))
    give(ready, make_shield(club))


def _hub(club, character):
    return reverse("characters:setup", args=[club.slug, character.pk])


def _finish(club, character):
    return reverse("characters:setup_finish", args=[club.slug, character.pk])


def _ac(character):
    return numbers.sheet_numbers(character)[("ac", "")].total


def test_hub_shows_ticked_box(login, player, club, ready, gear, monkeypatch):
    monkeypatch.setattr("player_characters.setup.blockers", lambda rows: [])
    body = login(player).get(_hub(club, ready)).content.decode()
    assert LABEL in body
    assert 'name="wear_gear"' in body and "checked" in body


def test_ready_with_box_wears_both_and_raises_ac(login, player, club, ready, gear, monkeypatch):
    monkeypatch.setattr("player_characters.setup.blockers", lambda rows: [])
    before = _ac(ready)
    login(player).post(_finish(club, ready), {"action": "ready", "wear_gear": "1"})
    assert set(WornItem.objects.values_list("role", flat=True)) == {"armor", "shield"}
    assert _ac(ready) != before


def test_ready_without_box_wears_nothing(login, player, club, ready, gear, monkeypatch):
    monkeypatch.setattr("player_characters.setup.blockers", lambda rows: [])
    login(player).post(_finish(club, ready), {"action": "ready"})
    assert not WornItem.objects.exists()


def test_stop_wears_nothing(login, player, club, ready, gear):
    login(player).post(_finish(club, ready), {"action": "stop", "wear_gear": "1"})
    assert not WornItem.objects.exists()


def test_no_box_when_nothing_is_unworn(login, player, club, ready, monkeypatch):
    monkeypatch.setattr("player_characters.setup.blockers", lambda rows: [])
    assert "wear_gear" not in login(player).get(_hub(club, ready)).content.decode()

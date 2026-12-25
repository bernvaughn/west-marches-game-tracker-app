"""Tests for the species speed in the play copy reference and the table sheet."""

import pytest
from django.urls import reverse

from character_options.models import Species
from play_tracker.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U832")]


@pytest.fixture
def dwarf(club, character):
    character.species_option = Species.objects.create(club=club, name="Dwarf", speed=30)
    character.save()
    return character


def _sheet(login, user, club, character):
    url = reverse("play_tracker:table_sheet", args=[club.slug, character.pk])
    return login(user).get(url).content.decode()


def test_new_copy_stores_speed(dwarf):
    copy = factories.make_play_copy(dwarf)
    assert copy.snapshot["reference"]["speed"] == 30


def test_table_sheet_prints_speed(login, club, player, dwarf):
    assert "30 ft" in _sheet(login, player, club, dwarf)


def test_table_sheet_without_speed_has_empty_box(login, club, player, character):
    body = _sheet(login, player, club, character)
    assert "wm-ts-box--small" in body and "ft</strong>" not in body


@pytest.mark.parametrize("drop_key", [False, True])
def test_old_copy_without_speed_renders(login, club, player, character, drop_key):
    copy = factories.make_play_copy(character)
    if drop_key:
        del copy.snapshot["reference"]["speed"]
    else:
        copy.snapshot["reference"]["speed"] = None
    copy.save()
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    assert login(player).get(url).status_code == 200


from character_build.tests import test_panel_speed  # noqa: E402

speedy = test_panel_speed.speedy


@pytest.mark.story("U1374")
def test_new_copy_stores_worked_speed(speedy):
    reference = factories.make_play_copy(speedy).snapshot["reference"]
    assert reference["speed"] == 40
    assert reference["speeds"] == [{"label": "Swim", "feet": 40}]


@pytest.mark.story("U1374")
def test_table_sheet_prints_worked_speed(login, club, player, speedy):
    body = _sheet(login, player, club, speedy)
    assert "40 ft" in body and "30 ft" not in body


@pytest.mark.story("U1374")
def test_no_species_has_no_speed(login, club, player, character):
    reference = factories.make_play_copy(character).snapshot["reference"]
    assert reference["speed"] is None and reference["speeds"] == []

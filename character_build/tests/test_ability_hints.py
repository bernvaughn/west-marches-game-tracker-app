"""Tests for the class hint on the ability scores page."""

from types import SimpleNamespace

import pytest
from django.urls import reverse

from character_build.ability_hints import HINTS, class_hint
from character_build.tests.ability_factories import KEYS

pytestmark = [pytest.mark.django_db, pytest.mark.story("U935")]


@pytest.mark.parametrize("name", sorted(HINTS))
def test_each_class_has_its_line(name):
    line = class_hint(SimpleNamespace(char_class=name.title()))
    assert line == HINTS[name]
    assert line.endswith(".")


def test_case_and_spaces_do_not_matter():
    fighter = "Fighters use Strength or Dexterity, then Constitution."
    assert class_hint(SimpleNamespace(char_class=" fighter ")) == fighter
    assert class_hint(SimpleNamespace(char_class="FIGHTER")) == fighter


@pytest.mark.parametrize("name", ["", None, "Artificer"])
def test_unknown_class_gives_nothing(name):
    assert class_hint(SimpleNamespace(char_class=name)) == ""


def _get(club, character, player, login, char_class):
    for key in KEYS:
        setattr(character, key, None)
    character.char_class = char_class
    character.save()
    url = reverse("character_build:abilities", args=[club.slug, character.pk])
    return login(player).get(url).content.decode()


def test_page_shows_the_line(club, character, player, login):
    body = _get(club, character, player, login, "Fighter")
    assert "Fighters use Strength or Dexterity, then Constitution." in body
    assert 'id="abilities-class-hint"' in body


@pytest.mark.parametrize("name", ["", "Artificer"])
def test_page_shows_no_line_for_other_classes(club, character, player, login, name):
    assert "abilities-class-hint" not in _get(club, character, player, login, name)

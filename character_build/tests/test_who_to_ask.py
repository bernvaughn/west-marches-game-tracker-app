"""The builder names one person to ask: your game master, or a club admin."""

import pytest
from django.urls import reverse

from character_build.tests.ability_factories import KEYS, ability_rules, assigned, owner_of
from character_build.tests.test_abilities_page import late
from character_build.views_choices import ALREADY_MADE

pytestmark = [pytest.mark.django_db, pytest.mark.story("U988")]


@pytest.fixture
def blank(character):
    for key in KEYS:
        setattr(character, key, None)
    character.save(update_fields=list(KEYS))
    return character


def _page(club, character, name):
    return reverse(f"character_build:{name}", args=[club.slug, character.pk])


def test_already_made_names_your_game_master():
    assert "your game master" in ALREADY_MADE
    assert "a game master" not in ALREADY_MADE


def test_choices_page_names_your_game_master(login, player, club, character):
    html = login(player).get(_page(club, character, "choices")).content.decode()
    assert "After that, your game master can change it." in html
    assert "a game master can" not in html


def test_abilities_page_names_your_game_master(login, player, club, blank, monkeypatch):
    ability_rules(club)
    assigned(blank, by=owner_of(blank))
    late(monkeypatch)
    html = login(player).get(_page(club, blank, "abilities")).content.decode()
    assert "After that, your game master can change them." in html
    assert "a game master can" not in html

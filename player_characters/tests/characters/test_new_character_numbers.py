"""Tests for U790: a new character's AC, max HP and carrying capacity are worked out."""

import pytest
from django.urls import reverse

from character_ac.models import CharacterAc
from character_build import numbers
from character_build.tests.ability_factories import ability_rules
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U790")]

FIELDS = ("armor_class", "max_hp", "carrying_capacity_lb")
POST = {
    "name": "Probe",
    "level": 1,
    "armor_class": 22,
    "max_hp": 99,
    "carrying_capacity_lb": 999,
    "portrait_color": "slate",
    "dexterity": 14,
}


def create_url(club):
    return reverse("characters:create", kwargs={"club_slug": club.slug})


def edit_url(club, character):
    return reverse("characters:edit", kwargs={"club_slug": club.slug, "pk": character.pk})


def has_input(html, name):
    return f'name="{name}"' in html


def test_player_without_free_entry_gets_no_inputs(club, login, player):
    ability_rules(club, free_on=False)
    html = login(player).get(create_url(club)).content.decode()
    for name in FIELDS:
        assert not has_input(html, name)
    assert "Set by hand" not in html
    assert "worked out on the sheet" in html


def test_player_post_cannot_set_the_numbers(club, login, player):
    ability_rules(club, free_on=False)
    response = login(player).post(create_url(club), POST)
    assert response.status_code == 302
    character = Character.objects.get(club=club, name="Probe")
    assert character.armor_class is None
    assert character.max_hp is None
    assert character.carrying_capacity_lb is None
    assert CharacterAc.objects.get(character=character).method == "worked"


def test_new_character_gets_worked_ac(club, login, player):
    ability_rules(club, free_on=False)
    login(player).post(create_url(club), {"name": "Probe", "level": 1, "portrait_color": "slate"})
    character = Character.objects.get(club=club, name="Probe")
    assert CharacterAc.objects.get(character=character).method == "worked"
    assert numbers.sheet_numbers(character)[("ac", "")] is not None


def test_gm_sees_set_by_hand_and_hand_ac_stays(club, login, game_master):
    html = login(game_master).get(create_url(club)).content.decode()
    assert "Set by hand" in html
    for name in FIELDS:
        assert has_input(html, name)
    post = {**POST, "owner": game_master.memberships.get(club=club).pk}
    assert login(game_master).post(create_url(club), post).status_code == 302
    character = Character.objects.get(club=club, name="Probe")
    assert character.armor_class == 22
    assert character.max_hp == 99
    assert character.carrying_capacity_lb == 999
    assert not CharacterAc.objects.filter(character=character, method="worked").exists()


def test_edit_form_keeps_the_fields(club, login, player, character):
    ability_rules(club, free_on=False)
    html = login(player).get(edit_url(club, character)).content.decode()
    for name in FIELDS:
        assert has_input(html, name)
    assert "Set by hand" not in html

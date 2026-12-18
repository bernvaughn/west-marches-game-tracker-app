"""Tests for the ability score history page."""

import pytest
from django.urls import reverse

from character_build.tests.ability_factories import assigned, owner_of, rolled

pytestmark = [pytest.mark.django_db, pytest.mark.story("U736")]


def history_url(club, character):
    return reverse("character_build:abilities_history", args=[club.slug, character.pk])


def test_owner_and_gm_see_rolls_and_changes(club, character, player, game_master, login):
    rolled(character, by=owner_of(character))
    assigned(character, by=owner_of(character))
    for user in (player, game_master):
        body = login(user).get(history_url(club, character)).content.decode()
        assert "Roll 4d6kh3" in body and "dice" in body
        assert "Standard array" in body


def test_empty_history(club, character, player, login):
    body = login(player).get(history_url(club, character)).content.decode()
    assert "No rolls or changes yet." in body


def test_other_player_gets_403(club, character, other_player, login):
    assert login(other_player).get(history_url(club, character)).status_code == 403

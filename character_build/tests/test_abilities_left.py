"""Tests for the score counts on the ability page."""

import pytest
from django.urls import reverse

from character_build.tests.ability_factories import KEYS, ability_rules, rolled

pytestmark = [pytest.mark.django_db]

TOTALS = (15, 14, 14, 12, 10, 8)


@pytest.fixture
def blank(character, club):
    ability_rules(club)
    for key in KEYS:
        setattr(character, key, None)
    character.save(update_fields=list(KEYS))
    rolled(character, totals=TOTALS)
    return character


def url(club, character):
    return reverse("character_build:abilities", args=[club.slug, character.pk]) + "?method=roll"


def post(client, club, character, values, action="preview"):
    data = {"method": "roll", "action": action, "note": ""}
    data.update(dict(zip(KEYS, map(str, values), strict=True)))
    return client.post(url(club, character), data)


@pytest.mark.story("U1124")
def test_page_shows_how_many_are_left(club, blank, player, login):
    body = login(player).get(url(club, blank)).content.decode()
    assert "14 (2 left)" in body and "15 (1 left)" in body


@pytest.mark.story("U1124")
def test_used_up_number_is_disabled_in_other_selects(club, blank, player, login):
    values = [14, 14, "", "", "", ""]
    body = post(login(player), club, blank, values).content.decode()
    assert "14 (0 left)" in body
    assert 'data-wm-total="2" disabled' in body or 'disabled data-wm-total="2"' in body
    one = post(login(player), club, blank, [14, "", "", "", "", ""]).content.decode()
    assert "14 (1 left)" in one


@pytest.mark.story("U1125")
def test_three_14s_give_400_and_the_new_error(club, blank, player, login):
    response = post(login(player), club, blank, [14, 14, 14, 12, 10, 8])
    assert response.status_code == 400
    assert "You have only two 14s." in response.content.decode()


@pytest.mark.story("U1125")
def test_right_six_numbers_give_200(club, blank, player, login):
    assert post(login(player), club, blank, [15, 14, 14, 12, 10, 8]).status_code == 200

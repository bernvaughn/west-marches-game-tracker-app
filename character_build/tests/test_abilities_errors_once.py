"""Tests that an over-used ability number shows its error once."""

import re

import pytest
from django.urls import reverse

from character_build.forms_abilities import AssignForm
from character_build.tests.ability_factories import KEYS, ability_rules, rolled
from character_build.views_abilities import _error_summary

pytestmark = [pytest.mark.django_db, pytest.mark.story("STORY_ID")]

ROLL = (14, 7, 13, 9, 14, 13)


@pytest.fixture
def blank(character, club):
    ability_rules(club)
    for key in KEYS:
        setattr(character, key, None)
    character.save(update_fields=list(KEYS))
    return character


def post(client, club, character, method, values):
    url = reverse("character_build:abilities", args=[club.slug, character.pk])
    data = {"method": method, "action": "preview", "note": ""}
    data.update(dict(zip(KEYS, map(str, values), strict=True)))
    return client.post(url + f"?method={method}", data)


def test_roll_repeated_number_shows_each_message_once(club, blank, player, login):
    rolled(blank, totals=ROLL)
    response = post(login(player), club, blank, "roll", [14] * 6)
    body = response.content.decode()
    assert response.status_code == 400
    assert body.count("You have only two 14s.") == 1 + 1  # summary and one field
    assert body.count("Assign each number of your roll once.") == 1
    assert len(re.findall(r'class="[^"]*is-invalid', body)) == 1
    assert "14 (0 left)" in body


def test_array_repeated_number_shows_each_message_once(club, blank, player, login):
    response = post(login(player), club, blank, "array", [15, 15, 13, 12, 10, 8])
    body = response.content.decode()
    assert response.status_code == 400
    assert body.count("You have only one 15.") == 2
    assert body.count("Use each of") == 1
    assert len(re.findall(r'class="[^"]*is-invalid', body)) == 1


def test_two_over_used_numbers_give_one_field_error_each(club):
    data = dict(zip(KEYS, ("14", "14", "14", "13", "13", "13"), strict=True))
    form = AssignForm(data, method="roll", numbers=ROLL, rules=ability_rules(club))
    assert not form.is_valid()
    assert sorted(set(form.errors) - {"__all__"}) == ["charisma", "constitution"]
    messages = [message for message, _anchor in _error_summary(form)]
    assert len(messages) == len(set(messages))

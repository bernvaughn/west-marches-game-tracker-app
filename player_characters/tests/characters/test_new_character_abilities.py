"""Tests for the ability method chooser and live panel on the new-character form."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from character_build.models import AbilityRoll, AbilityScoreChange, NewCharacterRoll
from character_build.tests.ability_factories import ability_rules
from player_characters.models import Character

pytestmark = pytest.mark.django_db

ARRAY = dict(
    zip(
        ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"),
        (15, 14, 13, 12, 10, 8),
        strict=True,
    )
)


def url(club):
    return reverse("characters:create", kwargs={"club_slug": club.slug})


def post(client, club, **fields):
    return client.post(url(club), {"name": "Nova", "level": 1, **fields})


@pytest.mark.story("U786")
def test_player_sees_only_allowed_methods_with_club_numbers(club, login, player):
    ability_rules(club, array_on=False, free_on=False, point_buy_budget=20, roll_formula="3d6")
    html = login(player).get(url(club)).content.decode()
    assert "Later" in html
    assert "Roll (3d6)" in html
    assert "Point buy (20 points)" in html
    assert "Standard array" not in html
    assert "Free entry" not in html


@pytest.mark.story("U786")
def test_free_entry_is_listed_last(club, login, player):
    html = login(player).get(url(club)).content.decode()
    order = [html.index(label) for label in ("Roll", "Standard array", "Point buy", "Free entry")]
    assert order == sorted(order)


@pytest.mark.story("U786")
def test_later_saves_blank_scores(club, login, player):
    assert post(login(player), club, ability_method="").status_code == 302
    character = Character.objects.get(name="Nova")
    assert character.strength is None
    assert character.ability_method == ""


@pytest.mark.story("U786")
def test_array_saves_method_scores_and_history(club, login, player):
    assert post(login(player), club, ability_method="array", **ARRAY).status_code == 302
    character = Character.objects.get(name="Nova")
    assert character.ability_method == "array"
    assert character.strength == 15
    assert AbilityScoreChange.objects.filter(character=character, new_method="array").exists()


@pytest.mark.story("U786")
def test_point_buy_saves(club, login, player):
    scores = dict.fromkeys(ARRAY, 10)
    assert post(login(player), club, ability_method="point_buy", **scores).status_code == 302
    assert Character.objects.get(name="Nova").ability_method == "point_buy"


@pytest.mark.story("U786")
def test_point_buy_over_budget_saves_nothing(club, login, player):
    scores = dict.fromkeys(ARRAY, 15)
    response = post(login(player), club, ability_method="point_buy", **scores)
    assert response.status_code == 200
    assert not Character.objects.filter(name="Nova").exists()


@pytest.mark.story("U788")
def test_roll_is_kept_and_claimed(club, login, player):
    client = login(player)
    first = post(client, club, action="roll", ability_method="roll").content.decode()
    second = post(client, club, action="roll", ability_method="roll").content.decode()
    membership = Membership.objects.get(user=player, club=club)
    roll = NewCharacterRoll.objects.get(membership=membership)
    assert NewCharacterRoll.objects.count() == 1
    assert ", ".join(str(n) for n in roll.totals) in first
    assert ", ".join(str(n) for n in roll.totals) in second
    assert not Character.objects.filter(name="Nova").exists()
    scores = dict(zip(ARRAY, roll.totals, strict=True))
    assert post(client, club, ability_method="roll", **scores).status_code == 302
    character = Character.objects.get(name="Nova")
    assert character.ability_method == "roll"
    assert AbilityRoll.objects.filter(character=character).count() == 1


@pytest.mark.story("U789")
@pytest.mark.parametrize("who", ["player", "game_master"])
def test_free_off_has_no_raw_boxes_and_refuses_a_post(club, login, request, who):
    ability_rules(club, free_on=False)
    user = request.getfixturevalue(who)
    client = login(user)
    html = client.get(url(club)).content.decode()
    assert 'name="strength"' not in html
    assert "Free entry" not in html
    owner = Membership.objects.get(user=user, club=club).pk
    scores = {"ability_method": "free", "owner": owner, **ARRAY}
    assert post(client, club, **scores).status_code == 200
    assert not Character.objects.filter(name="Nova").exists()


@pytest.mark.story("U789")
def test_scores_without_a_method_are_refused(club, login, player):
    response = post(login(player), club, **ARRAY)
    assert response.status_code == 200
    assert "Choose a method for your scores" in response.content.decode()
    assert not Character.objects.filter(name="Nova").exists()


@pytest.mark.story("U786")
def test_free_entry_with_final_scores_stores_a_hand_base(club, login, player):
    response = post(login(player), club, ability_method="free", final_scores="on", **ARRAY)
    assert response.status_code == 302
    character = Character.objects.get(name="Nova")
    assert character.ability_method == ""
    assert character.strength == 15


@pytest.mark.story("U787")
def test_preview_saves_nothing_and_shows_modifiers_and_points(club, login, player):
    scores = {**dict.fromkeys(ARRAY, 8), "strength": 15}
    response = post(login(player), club, action="preview", ability_method="point_buy", **scores)
    html = response.content.decode()
    assert response.status_code == 200
    assert not Character.objects.filter(name="Nova").exists()
    assert "modifier +2" in html
    assert "<strong>18</strong> of 27 points left" in html
    assert 'role="status"' in html

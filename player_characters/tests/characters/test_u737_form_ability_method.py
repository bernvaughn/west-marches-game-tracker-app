"""Tests for U737: the character form respects my ability score method."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import Membership
from character_build.tests.ability_factories import ability_rules, assigned
from player_characters.models import Character

pytestmark = pytest.mark.django_db

HELP = "Final scores, with every bonus."


def create_url(club):
    return reverse("characters:create", kwargs={"club_slug": club.slug})


def edit_url(club, character):
    return reverse("characters:edit", kwargs={"club_slug": club.slug, "pk": character.pk})


def abilities_url(club, character):
    return reverse("character_build:abilities", kwargs={"club_slug": club.slug, "pk": character.pk})


def has_inputs(html):
    return 'name="strength"' in html


@pytest.mark.story("U737")
def test_default_club_keeps_inputs(club, login, player, character):
    html = login(player).get(edit_url(club, character)).content.decode()
    assert has_inputs(html)
    assert HELP in html
    html = login(player).get(create_url(club)).content.decode()
    assert not has_inputs(html)
    assert "Free entry" in html


@pytest.mark.story("U737")
def test_free_off_player_has_no_inputs(club, login, player, character):
    ability_rules(club, free_on=False)
    html = login(player).get(create_url(club)).content.decode()
    assert not has_inputs(html)
    assert "Free entry" not in html
    assert "Later" in html
    html = login(player).get(edit_url(club, character)).content.decode()
    assert not has_inputs(html)
    assert "Entered by hand" in html
    assert abilities_url(club, character) in html


@pytest.mark.story("U737")
@pytest.mark.story("U789")
@pytest.mark.parametrize("who", ["game_master", "club_admin"])
def test_free_off_staff_keep_inputs_only_on_edit(club, login, character, request, who):
    ability_rules(club, free_on=False)
    user = request.getfixturevalue(who)
    client = login(user)
    response = client.get(create_url(club))
    assert response.status_code == 200
    assert not has_inputs(response.content.decode())
    assert has_inputs(client.get(edit_url(club, character)).content.decode())


@pytest.mark.story("U789")
@pytest.mark.parametrize("who", ["game_master", "club_admin"])
def test_free_off_staff_create_refuses_raw_scores(club, login, request, who):
    ability_rules(club, free_on=False)
    user = request.getfixturevalue(who)
    owner = Membership.objects.get(user=user, club=club)
    response = login(user).post(
        create_url(club), {"name": "Nova", "level": 1, "owner": owner.pk, "strength": 18}
    )
    assert response.status_code == 200
    assert not Character.objects.filter(owner=owner, name="Nova").exists()


@pytest.mark.story("U737")
@pytest.mark.parametrize("who", ["player", "game_master"])
def test_method_set_shows_read_only_base(club, login, character, request, who):
    assigned(character, method="array")
    user = request.getfixturevalue(who)
    html = login(user).get(edit_url(club, character)).content.decode()
    assert not has_inputs(html)
    assert "Standard array" in html
    assert abilities_url(club, character) in html
    assert "15 (+2)" in html


@pytest.mark.story("U737")
def test_post_cannot_change_scores(club, login, player, character):
    assigned(character, method="array")
    before = {n: getattr(character, n) for n in ("strength", "dexterity", "charisma")}
    r = login(player).post(
        edit_url(club, character), {"name": "Aria", "level": 1, "strength": 30, "charisma": 1}
    )
    assert r.status_code == 302
    character.refresh_from_db()
    assert character.ability_method == "array"
    assert {n: getattr(character, n) for n in before} == before


@pytest.mark.story("U737")
def test_create_post_refuses_scores_when_free_off(club, login, player):
    ability_rules(club, free_on=False)
    r = login(player).post(create_url(club), {"name": "Nova", "level": 1, "strength": 18})
    assert r.status_code == 200
    assert not Character.objects.filter(name="Nova").exists()


@pytest.mark.story("U737")
def test_edit_query_count_matches(club, login, player, character):
    client = login(player)
    client.get(edit_url(club, character))
    with CaptureQueriesContext(connection) as blank:
        client.get(edit_url(club, character))
    assigned(character, method="array")
    with CaptureQueriesContext(connection) as method:
        client.get(edit_url(club, character))
    assert len(method) <= len(blank)

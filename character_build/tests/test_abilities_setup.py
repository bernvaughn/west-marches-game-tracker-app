"""Tests for the ability scores page as a setup step."""

import pytest
from django.urls import reverse

from character_build.models import AbilityRoll
from character_build.tests.ability_factories import KEYS
from character_build.tests.test_abilities_page import ARRAY, post, url
from player_characters import setup

pytestmark = [pytest.mark.django_db, pytest.mark.story("U807")]


@pytest.fixture
def blank(character):
    for key in KEYS:
        setattr(character, key, None)
    character.save(update_fields=list(KEYS))
    return character


@pytest.fixture
def in_setup(blank):
    blank.setup_open = True
    blank.save(update_fields=["setup_open"])
    return blank


def data(**extra):
    out = {"method": "array", **{k: str(v) for k, v in ARRAY.items()}}
    out.update(extra)
    return out


def body(response):
    return response.content.decode()


def test_confirm_in_setup_goes_to_next_step(club, in_setup, player, login):
    response = post(login(player), club, in_setup, "array", ARRAY, action="confirm")
    in_setup.refresh_from_db()
    assert in_setup.strength == 15
    step = setup.step_after(in_setup, "abilities")
    assert response.status_code == 302
    assert response.url == (step.url if step else setup.hub_url(in_setup))


def test_hidden_confirm_without_action_saves(club, in_setup, player, login):
    response = login(player).post(url(club, in_setup), data(confirm="1"))
    in_setup.refresh_from_db()
    assert response.status_code == 302 and in_setup.strength == 15


def test_preview_with_confirm_field_saves_nothing(club, in_setup, player, login):
    response = login(player).post(url(club, in_setup), data(action="preview", confirm="1"))
    in_setup.refresh_from_db()
    assert response.status_code == 200 and in_setup.strength is None


def test_post_without_action_or_confirm_previews(club, in_setup, player, login):
    response = login(player).post(url(club, in_setup), data())
    in_setup.refresh_from_db()
    assert response.status_code == 200 and in_setup.strength is None


def test_confirm_outside_setup_returns_to_page(club, blank, player, login):
    response = post(login(player), club, blank, "array", ARRAY, action="confirm")
    assert response.status_code == 302 and response.url == url(club, blank)


def test_setup_get_shows_strip_one_h1_one_primary(club, in_setup, player, login):
    html = body(login(player).get(url(club, in_setup, query="?method=array")))
    assert 'aria-label="Setup progress"' in html
    assert html.count("<h1") == 1 and html.count("btn-primary") == 1


def test_setup_preview_shows_setup_row(club, in_setup, player, login):
    html = body(post(login(player), club, in_setup, "array", ARRAY))
    assert "Save and continue" in html and "Skip for now" in html
    assert html.count("<h1") == 1 and html.count("btn-primary") == 1


def test_outside_setup_has_no_strip_and_old_row(club, blank, player, login):
    client = login(player)
    assert 'aria-label="Setup progress"' not in body(client.get(url(club, blank)))
    html = body(post(client, club, blank, "array", ARRAY))
    assert "Confirm" in html and "Cancel" in html and "Save and continue" not in html


def test_two_errors_show_summary_one_does_not(club, in_setup, player, login):
    client = login(player)
    two = dict(ARRAY, strength="", dexterity="")
    html = body(post(client, club, in_setup, "array", two))
    assert "Fix these problems to save your scores." in html
    one = dict(ARRAY, strength="")
    assert "Fix these problems" not in body(post(client, club, in_setup, "array", one))


def test_roll_and_undo_in_setup_return_to_page(club, in_setup, player, login):
    client = login(player)
    response = client.post(reverse("character_build:abilities_roll", args=[club.slug, in_setup.pk]))
    assert response.status_code == 302
    assert response.url == url(club, in_setup) + "?method=roll"
    totals = AbilityRoll.objects.get(character=in_setup).totals
    saved = post(client, club, in_setup, "roll", dict(zip(KEYS, totals, strict=True)), "confirm")
    assert saved.status_code == 302
    response = client.post(reverse("character_build:abilities_undo", args=[club.slug, in_setup.pk]))
    assert response.status_code == 302 and response.url == url(club, in_setup)

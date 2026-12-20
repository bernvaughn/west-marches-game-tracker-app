"""Tests of the Hit points page as a setup step."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from character_build import hit_points, hp_choices
from character_build.forms_hp import ChooseForm
from character_build.models import HitPointLevel
from character_build.tests import hp_factories as factories
from player_characters import setup

pytestmark = [pytest.mark.django_db, pytest.mark.story("U809")]


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def fighter(club, owner):
    character = factories.new_fighter(club, owner, level=5)
    character.setup_open = True
    character.save(update_fields=["setup_open"])
    return character


def _url(club, character):
    return reverse(
        "character_build:hit_points", kwargs={"club_slug": club.slug, "pk": character.pk}
    )


def _post_all(fighter, method="fixed"):
    data = {"action": "choose"}
    for n in (2, 3, 4, 5):
        data[f"choose-lv_{fighter.class_option.pk}_{n}"] = method
    return data


def _next(fighter):
    step = setup.step_after(fighter, "hit_points")
    return step.url if step else setup.hub_url(fighter)


def test_choosing_all_levels_opens_the_next_step(club, fighter, player, login):
    response = login(player).post(_url(club, fighter), _post_all(fighter))
    assert response.status_code == 302
    assert response["Location"] == _next(fighter)


def test_stays_on_the_page_while_a_level_waits(club, fighter, player, login, monkeypatch):
    original = ChooseForm.picks
    monkeypatch.setattr(ChooseForm, "picks", lambda self: original(self)[:1])
    response = login(player).post(_url(club, fighter), _post_all(fighter))
    assert response.status_code == 302
    assert response["Location"] == _url(club, fighter)


def test_closed_setup_returns_to_the_page(club, fighter, player, login):
    fighter.setup_open = False
    fighter.save(update_fields=["setup_open"])
    response = login(player).post(_url(club, fighter), _post_all(fighter))
    assert response["Location"] == _url(club, fighter)


def test_page_in_setup(club, fighter, player, login):
    html = login(player).get(_url(club, fighter)).content.decode()
    assert html.count("<h1") == 1
    assert "wm-setup-progress" in html
    assert "Save and continue" in html
    assert "Confirm" not in html


def test_page_outside_setup(club, fighter, player, login):
    fighter.setup_open = False
    fighter.save(update_fields=["setup_open"])
    html = login(player).get(_url(club, fighter)).content.decode()
    assert html.count("Confirm") == 1
    assert "wm-setup-progress" not in html


def test_continue_link_when_no_level_waits(club, fighter, owner, player, login):
    levels = hit_points.pending_levels(fighter)
    hp_choices.choose(
        fighter, [(lv.character_class, lv.class_level, "fixed") for lv in levels], by=owner
    )
    html = login(player).get(_url(club, fighter)).content.decode()
    assert f'href="{_next(fighter)}"' in html
    assert ">Continue</a>" in html
    assert html.count("btn btn-primary") == 1


def test_restore_keeps_the_page_in_setup(club, fighter, owner, player, login):
    response = login(player).post(_url(club, fighter), {"action": "restore"})
    assert response.status_code in (302, 403)
    if response.status_code == 302:
        assert response["Location"] == _url(club, fighter)


def test_clear_keeps_the_page_in_setup(club, fighter, owner, player, login):
    levels = hit_points.pending_levels(fighter)
    hp_choices.choose(
        fighter, [(lv.character_class, lv.class_level, "fixed") for lv in levels], by=owner
    )
    row = HitPointLevel.objects.filter(character=fighter).first()
    url = reverse(
        "character_build:hit_point_clear",
        kwargs={"club_slug": club.slug, "pk": fighter.pk, "row_pk": row.pk},
    )
    response = login(player).post(url)
    assert response["Location"] == _url(club, fighter)

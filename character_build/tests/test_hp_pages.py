"""Tests of the Hit points page, the clear URL and the history page."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from character_build import hit_points, hp_choices
from character_build.models import HitPointChange, HitPointLevel, HitPointRule
from character_build.tests import hp_factories as factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U745")]


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def fighter(club, owner):
    return factories.new_fighter(club, owner, level=5)


def _url(club, character, name="hit_points"):
    return reverse(f"character_build:{name}", kwargs={"club_slug": club.slug, "pk": character.pk})


def _clear_url(club, character, row):
    return reverse(
        "character_build:hit_point_clear",
        kwargs={"club_slug": club.slug, "pk": character.pk, "row_pk": row.pk},
    )


def _post_all(fighter, method):
    data = {"action": "choose"}
    for n in (2, 3, 4, 5):
        data[f"choose-lv_{fighter.class_option.pk}_{n}"] = method
    return data


def test_the_owner_sees_every_level_and_one_confirm(club, fighter, player, login):
    response = login(player).get(_url(club, fighter))
    html = response.content.decode()
    assert response.status_code == 200
    assert html.count("Roll d10") == 4 and html.count("Take 6") == 4
    assert html.count("Confirm") == 1


@pytest.mark.parametrize(
    ("rule", "shown", "hidden"), [("fixed", "Take 6", "Roll d10"), ("roll", "Roll d10", "Take 6")]
)
def test_the_rule_limits_the_options(club, fighter, player, login, rule, shown, hidden):
    HitPointRule.objects.create(club=club, method=rule)
    html = login(player).get(_url(club, fighter)).content.decode()
    assert shown in html and hidden not in html


def test_another_player_is_refused(club, fighter, other_player, login):
    assert login(other_player).get(_url(club, fighter)).status_code == 403


def test_choosing_all_levels(club, fighter, player, login):
    response = login(player).post(_url(club, fighter), _post_all(fighter, "fixed"))
    assert response.status_code == 302
    assert HitPointLevel.objects.filter(character=fighter).count() == 4


def test_a_missing_level_is_an_error(club, fighter, player, login):
    data = _post_all(fighter, "fixed")
    data.pop(f"choose-lv_{fighter.class_option.pk}_5")
    assert login(player).post(_url(club, fighter), data).status_code == 400
    assert not HitPointLevel.objects.exists()


def test_the_owner_undoes_a_fixed_level_by_the_clear_url(club, fighter, owner, player, login):
    (row,) = hp_choices.choose(fighter, [(fighter.class_option, 2, "fixed")], by=owner)
    assert login(player).post(_clear_url(club, fighter, row)).status_code == 302
    assert not HitPointLevel.objects.exists()


def test_the_owner_cannot_clear_a_roll(club, fighter, owner, player, login):
    (row,) = hp_choices.choose(fighter, [(fighter.class_option, 2, "roll")], by=owner)
    assert login(player).post(_clear_url(club, fighter, row)).status_code == 403
    assert HitPointLevel.objects.count() == 1


def test_a_gm_clears_with_a_note_and_another_player_cannot(
    club, fighter, owner, game_master, other_player, login
):
    (row,) = hp_choices.choose(fighter, [(fighter.class_option, 2, "roll")], by=owner)
    assert login(other_player).post(_clear_url(club, fighter, row)).status_code == 403
    client = login(game_master)
    client.post(_clear_url(club, fighter, row), {"note": ""})
    assert HitPointLevel.objects.count() == 1
    client.post(_clear_url(club, fighter, row), {"note": "Wrong"})
    assert not HitPointLevel.objects.exists()


def test_a_gm_sets_a_value(club, fighter, game_master, login):
    data = {"action": "set", "level": f"{fighter.class_option.pk}:3", "value": "8", "note": "Table"}
    assert login(game_master).post(_url(club, fighter), data).status_code == 302
    assert HitPointLevel.objects.get().value == 8


def test_a_player_cannot_set_a_value(club, fighter, player, login):
    data = {"action": "set", "level": f"{fighter.class_option.pk}:3", "value": "8", "note": "x"}
    assert login(player).post(_url(club, fighter), data).status_code == 403


def test_replace_and_restore_the_hand_number(club, owner, player, login):
    hand = factories.hand_fighter(club, owner, level=3, max_hp=28)
    client = login(player)
    assert "Replace the hand number" in client.get(_url(club, hand)).content.decode()
    form = client.get(_url(club, hand) + "?replace=1").content.decode()
    assert "replace-lv_" in form
    data = {"action": "replace"}
    data.update({f"replace-lv_{hand.class_option.pk}_{n}": "fixed" for n in (2, 3)})
    assert client.post(_url(club, hand), data).status_code == 302
    hand.refresh_from_db()
    assert hand.max_hp is None
    assert "Put back the hand number" in client.get(_url(club, hand)).content.decode()
    assert client.post(_url(club, hand), {"action": "restore"}).status_code == 302
    hand.refresh_from_db()
    assert hand.max_hp == 28


def test_the_history_page_lists_the_changes(club, fighter, owner, player, login):
    hp_choices.choose(fighter, [(fighter.class_option, 2, "roll")], by=owner, rng=None)
    response = login(player).get(_url(club, fighter, "hit_points_history"))
    assert response.status_code == 200
    assert "Rolled:" in response.content.decode()
    assert HitPointChange.objects.count() == 1


def test_the_empty_history_page(club, fighter, player, login):
    response = login(player).get(_url(club, fighter, "hit_points_history"))
    assert "No hit point changes yet." in response.content.decode()


def test_the_sheet_shows_the_section(club, fighter, player, login):
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": fighter.pk})
    html = login(player).get(url).content.decode()
    assert "Choose hit points" in html
    assert hit_points.pending_levels(fighter)

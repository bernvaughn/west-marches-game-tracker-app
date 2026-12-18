"""Tests for the Hit points card on Club settings (U741)."""

import pytest
from django.urls import reverse

from accounts.tests.test_club_settings_one_save import _post_data
from character_build.models import HitPointRule

pytestmark = [pytest.mark.django_db, pytest.mark.story("U741")]


def _url(club):
    return reverse("accounts:club_settings", args=[club.slug])


def test_default_shown_and_nothing_written(club, club_admin, login):
    body = login(club_admin).get(_url(club)).content.decode()
    assert "Player chooses roll or fixed value" in body
    form = login(club_admin).get(_url(club)).context["hp_form"]
    assert form["hit_point_method"].value() == "both"
    assert not HitPointRule.objects.filter(club=club).exists()


def test_save_and_change(club, club_admin, login):
    c = login(club_admin)
    c.post(_url(club), _post_data(club, hit_point_method="fixed"))
    assert HitPointRule.objects.get(club=club).method == "fixed"
    c.post(_url(club), _post_data(club, hit_point_method="roll"))
    assert list(HitPointRule.objects.filter(club=club).values_list("method", flat=True)) == ["roll"]


def test_invalid_other_card_saves_nothing(club, club_admin, login):
    c = login(club_admin)
    c.post(_url(club), _post_data(club, hit_point_method="fixed", starting_level="0"))
    assert not HitPointRule.objects.filter(club=club).exists()


def test_bad_value_saves_nothing(club, club_admin, login):
    c = login(club_admin)
    r = c.post(_url(club), _post_data(club, hit_point_method="nope", starting_level="7"))
    assert "Nothing was saved" in r.content.decode()
    club.refresh_from_db()
    assert club.starting_level != 7
    assert not HitPointRule.objects.filter(club=club).exists()


def test_player_cannot_set_rule(club, player, login):
    r = login(player).post(_url(club), _post_data(club, hit_point_method="fixed"))
    assert r.status_code == 403
    assert not HitPointRule.objects.filter(club=club).exists()

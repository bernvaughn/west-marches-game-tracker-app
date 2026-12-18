"""Tests for the Ability scores card on Club settings (U734)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.tests.test_club_settings_one_save import _post_data
from character_build.models import ClubAbilityRules

pytestmark = [pytest.mark.django_db, pytest.mark.story("U734")]


def _url(club):
    return reverse("accounts:club_settings", args=[club.slug])


def test_get_shows_defaults_and_writes_nothing(club_admin, login, club):
    c = login(club_admin)
    with CaptureQueriesContext(connection) as ctx:
        r = c.get(_url(club))
    html = r.content.decode()
    assert 'id="ability-scores"' in html
    assert html.count("checked") >= 4
    assert 'value="27"' in html
    assert 'value="4d6kh3"' in html
    assert "4d6, drop the lowest" in html
    assert "existing rolls" in html or "keeps that roll" in html
    assert not ClubAbilityRules.objects.filter(club=club).exists()
    rules = [q["sql"] for q in ctx.captured_queries if "abilityrules" in q["sql"].lower()]
    assert len(rules) == 1
    assert not any(q.startswith("INSERT") for q in rules)


def test_valid_post_saves_with_other_cards(club_admin, login, club):
    c = login(club_admin)
    other = "Europe/London" if club.timezone != "Europe/London" else "UTC"
    data = _post_data(club, timezone=other, roll_formula="3D6", point_buy_budget="20")
    del data["free_on"]
    assert c.post(_url(club), data).status_code == 302
    rules = ClubAbilityRules.objects.get(club=club)
    assert rules.roll_formula == "3d6"
    assert rules.point_buy_budget == 20
    assert rules.free_on is False
    club.refresh_from_db()
    assert club.timezone == other


def test_all_off_is_refused_once(club_admin, login, club):
    c = login(club_admin)
    data = _post_data(club)
    for name in ("roll_on", "array_on", "point_buy_on", "free_on"):
        data.pop(name, None)
    r = c.post(_url(club), data)
    html = r.content.decode()
    assert r.status_code == 200
    assert "Nothing was saved" in html
    assert html.count("Turn on at least one method.") == 1
    assert "is violated" not in html
    assert not ClubAbilityRules.objects.filter(club=club).exists()


@pytest.mark.parametrize("formula", ["5d6kh9", "abc", "3d6+40"])
def test_bad_formula_is_refused(club_admin, login, club, formula):
    c = login(club_admin)
    r = c.post(_url(club), _post_data(club, roll_formula=formula))
    assert r.status_code == 200
    assert "Nothing was saved" in r.content.decode()
    assert not ClubAbilityRules.objects.filter(club=club).exists()


def test_budget_over_54_is_refused(club_admin, login, club):
    c = login(club_admin)
    r = c.post(_url(club), _post_data(club, point_buy_budget="55"))
    assert r.status_code == 200
    assert not ClubAbilityRules.objects.filter(club=club).exists()

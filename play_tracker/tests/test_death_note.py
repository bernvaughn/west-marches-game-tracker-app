"""The death save line and the amount hint on the play copy."""

import re

import pytest
from django.urls import reverse

from accounts.models import Membership
from play_tracker import actions
from play_tracker.tests import factories

pytestmark = pytest.mark.django_db

JSON = {"HTTP_ACCEPT": "application/json"}
ZERO = "At 0 HP. Roll a death save at the start of each of your turns."
STABLE = "Stable. You are no longer dying."
DIED = "Three failures. Your character has died. Tell your GM."


def _state(hp=0, ds=0, df=0):
    return {"hp": hp, "temp_hp": 0, "death": {"success": ds, "fail": df}, "spent": {}}


@pytest.fixture
def wiz(club, player):
    return factories.wizard(club, Membership.objects.get(user=player, club=club))


@pytest.fixture
def copy(wiz):
    return factories.make_play_copy(wiz)


def _act(login, player, club, copy, **data):
    url = reverse("play_tracker:act", args=[club.slug, copy.pk])
    return login(player).post(url, data, **JSON).json()


@pytest.mark.story("U1771")
def test_death_note_rows():
    assert actions.death_note(_state(5, 0, 3)) == ""
    assert actions.death_note(_state(0)) == ZERO
    assert actions.death_note(_state(0, 2, 2)) == ZERO
    assert actions.death_note(_state(0, 3, 0)) == STABLE
    assert actions.death_note(_state(0, 0, 3)) == DIED
    assert actions.death_note(_state(0, 3, 3)) == DIED


@pytest.mark.story("U1771")
def test_view_lines_follow_hp_and_marks(club, copy, login, player):
    data = _act(login, player, club, copy, op="damage", amount="9999")
    assert data["death_note"] == ZERO
    assert ZERO in data["announce"]
    for _ in range(3):
        data = _act(login, player, club, copy, op="death_mark", which="fail")
    assert data["death_note"] == DIED
    url = reverse("play_tracker:undo", args=[club.slug, copy.pk])
    data = login(player).post(url, **JSON).json()
    assert data["death_note"] == ZERO
    for _ in range(3):
        data = _act(login, player, club, copy, op="death_mark", which="success")
    assert data["death_note"] == STABLE
    data = _act(login, player, club, copy, op="heal", amount="3")
    assert data["death_note"] == ""


@pytest.mark.story("U1771")
def test_page_line_and_amount_help(club, copy, login, player):
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    _act(login, player, club, copy, op="heal", amount="5")
    html = login(player).get(url).content.decode()
    assert re.search(r"data-pc-death-note hidden>\s*</p>", html)
    assert 'id="pc-amount-help"' in html
    assert 'aria-describedby="pc-amount-help"' in html
    _act(login, player, club, copy, op="damage", amount="9999")
    html = login(player).get(url).content.decode()
    assert ZERO in html


@pytest.mark.story("U1771")
def test_blank_damage_takes_one(club, copy, login, player):
    before = _act(login, player, club, copy, op="heal", amount="1")["state"]["hp"]
    after = _act(login, player, club, copy, op="damage")["state"]["hp"]
    assert after == before - 1

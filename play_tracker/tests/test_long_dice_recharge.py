"""A feature use that comes back after a number of long rests, on the play copy."""

import json
from unittest import mock

import pytest
from django.urls import reverse

from accounts.models import Membership
from play_tracker import printing, rests
from play_tracker import state as state_mod
from play_tracker.tests import factories
from play_tracker.tests.test_play_tabs_browser import CLIPPED, _open, _session_id
from play_tracker.tracker import Box

pytestmark = [pytest.mark.django_db, pytest.mark.story("U859")]
JSON = {"HTTP_ACCEPT": "application/json"}
SNAP = {"boxes": [{"key": "b", "count": 1, "recharge": "long_dice"}]}


@pytest.fixture
def setup(club, player):
    char = factories.wizard(club, Membership.objects.get(user=player, club=club))
    feat = factories.feature_with_uses(char, "long_dice", count=1, name="Lethargy Resilience")
    feat.recharge_dice = "1d4"
    feat.save()
    return char, feat, factories.make_play_copy(char)


def _urls(club, copy):
    args = [club.slug, copy.pk]
    return {
        name: reverse(f"play_tracker:{name}", args=args)
        for name in ("act", "rest", "undo", "play_copy")
    }


def test_spend_with_wait_sets_wait_on_last_use():
    base = state_mod.full_state({})
    out = rests.spend_with_wait(base, "b", 2, 3)
    assert out["spent"] == {"b": 1} and out["wait"] == {}
    out = rests.spend_with_wait(out, "b", 2, 3)
    assert out["spent"] == {"b": 2} and out["wait"] == {"b": 3}
    assert base["wait"] == {}


def test_clean_keeps_and_drops_wait():
    good = {"spent": {"b": 1}, "wait": {"b": 3}}
    assert state_mod.clean(good, SNAP)["wait"] == {"b": 3}
    for bad in ({"b": 0}, {"b": 31}, {"b": "x"}, {"zz": 2}):
        assert state_mod.clean({"spent": {"b": 1}, "wait": bad}, SNAP)["wait"] == {}
    assert state_mod.clean({"spent": {}, "wait": {"b": 2}}, SNAP)["wait"] == {}


def test_long_rest_counts_down_and_other_rests_leave_it():
    state = {**state_mod.full_state(SNAP), "spent": {"b": 1}, "wait": {"b": 3}}
    state = rests.long_rest(state, SNAP)
    assert state["spent"] == {"b": 1} and state["wait"] == {"b": 2}
    assert rests.short_rest(state, SNAP)["wait"] == {"b": 2}
    assert rests.new_day(state, SNAP)["spent"] == {"b": 1}
    state = rests.long_rest(state, SNAP)
    state = rests.long_rest(state, SNAP)
    assert state["spent"] == {} and state["wait"] == {}


def test_spent_box_without_wait_comes_back():
    state = {**state_mod.full_state(SNAP), "spent": {"b": 1}}
    assert rests.long_rest(state, SNAP)["spent"] == {}


def test_old_snapshot_box_loads():
    box = Box("k", "feature_use", "K", 1, "long", "features")
    assert box.recharge_dice == ""


def test_typed_roll_then_rests_and_undo(club, player, login, setup):
    _char, feat, copy = setup
    box = f"feature-{feat.pk}"
    urls = _urls(club, copy)
    client = login(player)
    html = client.get(urls["play_copy"]).content.decode()
    assert "Your 1d4 roll" in html
    spend = {"op": "spend", "box": box}
    assert client.post(urls["act"], spend | {"roll": "9"}, **JSON).status_code == 400
    assert client.post(urls["act"], spend | {"roll": "x"}, **JSON).status_code == 400
    response = client.post(urls["act"], spend | {"roll": "3"}, **JSON)
    assert response.status_code == 200
    assert json.loads(response.content)["state"]["wait"] == {box: 3}
    assert "Back after 3 more long rests" in client.get(urls["play_copy"]).content.decode()
    client.post(urls["rest"], {"rest": "long"})
    copy.refresh_from_db()
    assert copy.state["wait"] == {box: 2}
    client.post(urls["rest"], {"rest": "long"})
    assert "Back after 1 more long rest<" in client.get(urls["play_copy"]).content.decode()
    client.post(urls["rest"], {"rest": "long"})
    copy.refresh_from_db()
    assert copy.state["spent"] == {} and copy.state["wait"] == {}
    client.post(urls["undo"])
    copy.refresh_from_db()
    assert copy.state["wait"] == {box: 1} and copy.state["spent"] == {box: 1}


def test_blank_roll_uses_the_dice(club, player, login, setup):
    _char, feat, copy = setup
    urls = _urls(club, copy)
    with mock.patch("secrets.SystemRandom") as rng:
        rng.return_value.randint.return_value = 2
        response = login(player).post(
            urls["act"], {"op": "spend", "box": f"feature-{feat.pk}"}, **JSON
        )
    assert json.loads(response.content)["state"]["wait"] == {f"feature-{feat.pk}": 2}
    copy.refresh_from_db()
    change = copy.changes.latest("pk")
    assert change.summary == "Spend Lethargy Resilience: back after 2 more long rests (rolled 1d4)"


def test_printing_groups_in_long_rest():
    groups = dict(printing.FEATURE_GROUPS)
    assert "long_dice" in groups["Long rest"]


@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 1280])
def test_wait_text_shows_without_reload(transactional_db, live_server, club, player, setup, width):
    from playwright.sync_api import sync_playwright

    _char, feat, copy = setup
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, club, session_id, copy, width)
        try:
            form = page.locator(f"#pc-box-feature-{feat.pk}")
            form.locator('input[name="roll"]').fill("3")
            form.locator(".wm-pc-circle").first.click()
            form.get_by_text("Back after 3 more long rests").wait_for()
            assert not form.locator("[data-pc-roll]").is_visible()
            assert form.locator("[data-pc-wait]").is_visible()
            assert page.eval_on_selector_all(".wm-pc-box", CLIPPED) == []
        finally:
            browser.close()

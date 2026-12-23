"""Behaviour tests for static/js/starting_reveal.js.

Node runs the real script against a small fake DOM with a fake clock
(starting_reveal_harness.js). Each test plays one scenario and checks the
final state. Skipped when Node is not installed.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from django.utils.html import strip_tags

from ledger.coins import UNIT_NAMES
from ledger.templatetags.coins import coins

HERE = Path(__file__).resolve().parent
STATIC_DIR = HERE.parent.parent.parent / "static"
HARNESS = HERE / "starting_reveal_harness.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")

ANNOUNCEMENT = "You received: +1 Backpack, +2 Rations, +1 Rope. Starting coins: 15 gp."


def run(scenario, reduced=False, extra=()):
    out = subprocess.run(
        [NODE, str(HARNESS), str(STATIC_DIR), scenario, "1" if reduced else "0", *extra],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return json.loads(out.stdout)


@pytest.mark.story("U976")
def test_done_writes_the_live_text_then_moves_on_after_the_wait():
    r = run("first-play")
    assert r["start"]["live"] == ""
    assert r["done"]["live"] == ANNOUNCEMENT
    assert r["before"]["navigations"] == []
    assert r["after"]["navigations"] == ["/sheet/"]
    assert r["later"]["navigations"] == ["/sheet/"]


@pytest.mark.story("U976")
def test_click_before_done_stays_on_page():
    end = run("click-before-done")["end"]
    assert end["live"] == ANNOUNCEMENT
    assert end["navigations"] == []


@pytest.mark.story("U976")
def test_click_after_done_cancels_the_move():
    end = run("click-after-done")["end"]
    assert end["navigations"] == []


@pytest.mark.story("U976")
def test_hidden_tab_stays_on_page():
    end = run("tab-hidden")["end"]
    assert end["live"] == ANNOUNCEMENT
    assert end["navigations"] == []


@pytest.mark.story("U976")
def test_replay_clears_the_text_and_moves_on_again():
    r = run("replay")
    assert r["running"]["live"] == ""
    assert r["stayed"]["navigations"] == []
    assert r["end"]["live"] == ANNOUNCEMENT
    assert r["end"]["navigations"] == ["/sheet/"]


@pytest.mark.story("U976")
def test_reduced_motion_never_moves_on():
    r = run("first-play", reduced=True)
    assert r["done"]["live"] == ANNOUNCEMENT
    assert r["later"]["navigations"] == []


@pytest.mark.story("U976")
def test_reduced_motion_turned_on_mid_run_cancels_the_move():
    end = run("reduced-motion-turned-on")["end"]
    assert end["live"] == ANNOUNCEMENT
    assert end["navigations"] == []


@pytest.mark.story("U976")
def test_done_before_setup_still_moves_on():
    r = run("setup-after-done", extra=("done-before",))
    assert r["end"]["live"] == ANNOUNCEMENT
    assert r["end"]["navigations"] == ["/sheet/"]


@pytest.mark.story("U976")
def test_no_engine_button_counts_as_done():
    r = run("setup-after-done", extra=("no-button",))
    assert r["end"]["live"] == ANNOUNCEMENT
    assert r["end"]["navigations"] == ["/sheet/"]


@pytest.mark.story("U921")
def test_no_auto_advance_attribute_keeps_the_page_in_place():
    r = run("first-play", extra=("noadvance",))
    assert r["after"]["live"] == ANNOUNCEMENT
    assert r["later"]["navigations"] == []


@pytest.mark.story("U986")
def test_coin_units_script_names_match_server_names():
    source = (STATIC_DIR / "js" / "coin_units.js").read_text()
    block = source[source.index("var NAMES = {") :].split("};")[0]
    names = dict(re.findall(r'(\w+): "([^"]+)"', block))
    assert names == UNIT_NAMES


@pytest.mark.story("U986")
@pytest.mark.parametrize("cp", [0, 5, 1500, 1234567, 1000000000, -1500])
def test_rendered_coins_read_the_same_as_the_server(cp):
    out = run("render", extra=(json.dumps([cp]),))
    assert out["renders"] == [strip_tags(coins(cp))]


@pytest.mark.story("U986")
def test_final_coins_have_unit_markup_and_visible_text_is_unchanged():
    r = run("render", extra=(json.dumps([1500]),))
    assert r["visible"] == "15 gp"
    assert r["units"][0]["title"] == "gold pieces"

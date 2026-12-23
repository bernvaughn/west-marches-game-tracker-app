import re

import pytest

from core.stat_help import STAT_HELP

from .test_sheet import u

SHEET_KEYS = [
    "level",
    "ac",
    "hp",
    "passive_perception",
    "initiative",
    "xp",
    "ability_score",
    "ability_modifier",
    "proficiency_bonus",
    "saving_throw",
    "skill",
    "carrying_capacity",
]


@pytest.fixture
def sheet_html(club, login, player, funded):
    c = login(player)
    return c.get(u("characters:detail", club, funded.pk)).content.decode()


# The numbers panel (E3) and the armor class and hit points panels explain the same stats in
# their own sections, so a key can show more than once on the whole sheet. Each section
# still shows one control per stat.
COMBAT_KEYS = ["ac", "hp", "passive_perception", "initiative", "xp"]


def _count(html, key):
    return html.count(f'aria-label="What is {STAT_HELP[key][0]}?"')


@pytest.mark.story("U987")
@pytest.mark.parametrize("key", SHEET_KEYS)
def test_sheet_shows_each_explain_control(sheet_html, key):
    sentence = STAT_HELP[key][1]
    assert _count(sheet_html, key) >= 1
    assert sentence.replace("'", "&#x27;") in sheet_html or sentence in sheet_html


@pytest.mark.story("U987")
@pytest.mark.parametrize("key", COMBAT_KEYS)
def test_combat_box_has_one_control_per_stat(sheet_html, key):
    box = sheet_html.split('id="sheet-combat"', 1)[1].split("</dl>", 1)[0]
    assert _count(box, key) == 1


@pytest.mark.story("U987")
@pytest.mark.parametrize("key", ["level", "carrying_capacity", "proficiency_bonus"])
def test_single_place_stats_show_once(sheet_html, key):
    assert _count(sheet_html, key) == 1


@pytest.mark.story("U987")
def test_sheet_explain_controls_hide_in_print(sheet_html):
    wraps = re.findall(r'<span class="([^"]*wm-explain-wrap[^"]*)"', sheet_html)
    assert len(wraps) >= len(SHEET_KEYS)
    assert all("no-print" in w.split() for w in wraps)


@pytest.mark.story("U987")
def test_speed_control_comes_once_from_the_numbers_panel(sheet_html):
    assert _count(sheet_html, "speed") == 1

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


@pytest.mark.story("U987")
@pytest.mark.parametrize("key", SHEET_KEYS)
def test_sheet_shows_each_explain_control_once(sheet_html, key):
    label, sentence = STAT_HELP[key]
    assert sheet_html.count(f'aria-label="What is {label}?"') == 1
    assert sentence.replace("'", "&#x27;") in sheet_html or sentence in sheet_html


@pytest.mark.story("U987")
def test_sheet_explain_controls_hide_in_print(sheet_html):
    wraps = re.findall(r'<span class="([^"]*wm-explain-wrap[^"]*)"', sheet_html)
    assert len(wraps) >= len(SHEET_KEYS)
    assert all("no-print" in w.split() for w in wraps)


@pytest.mark.story("U987")
def test_sheet_has_no_speed_control(sheet_html):
    assert f'aria-label="What is {STAT_HELP["speed"][0]}?"' not in sheet_html

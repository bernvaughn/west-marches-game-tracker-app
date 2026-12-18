import pytest

from player_characters.tests.characters.test_sheet import u


@pytest.fixture
def sheet(funded):
    return funded


@pytest.mark.story("U59")
def test_row_actions_are_icon_buttons(club, login, player, sheet):
    html = login(player).get(u("characters:detail", club, sheet.pk)).content.decode()
    assert html.count("wm-row-menu-toggle") == 1
    assert 'aria-label="Actions for ' in html
    assert 'aria-label="Mark as junk"' in html
    # The top-bar shortcuts (U60) carry the attribute too; count the page body only.
    assert html[html.index("<main") :].count("data-wm-tooltip") >= 2
    assert "#tag" in html and "#printer" in html
    assert "layout=full" in html and "layout=grid" in html
    assert "js/tooltips.js" in html

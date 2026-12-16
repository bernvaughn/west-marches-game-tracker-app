"""All ranked stats cards share one row style (U511)."""

import pytest
from django.conf import settings
from django.template.loader import render_to_string

pytestmark = [pytest.mark.story("U511"), pytest.mark.django_db]

BASE = "player_characters/stats/cards/"
ROWS = [
    {"rank": 1, "name": "Aria", "url": "/c/1/", "amount": 12345, "count": 3, "total_cp": 12345},
    {"rank": 2, "name": "Borin", "url": None, "amount": 99, "count": 1, "total_cp": 99},
]
CARDS = [
    "coins_richest",
    "coins_poorest",
    "item_value",
    "hoard",
    "junk_for_sale",
    "_mix_list",
]


def _render(card, sees_amounts, rows=ROWS):
    return render_to_string(
        f"{BASE}{card}.html",
        {"data": {"rows": rows}, "viewer": type("V", (), {"sees_amounts": sees_amounts})()},
    )


@pytest.mark.parametrize("card", CARDS)
def test_card_uses_ranked_rows(card):
    html = _render(card, True)
    assert html.count('class="wm-ranked-row"') == 2
    assert '<span class="wm-rank">1</span>' in html
    assert '<a href="/c/1/">Aria</a>' in html
    assert "<table" not in html
    assert "wm-chip" not in html


@pytest.mark.parametrize("card", ["coins_richest", "coins_poorest", "item_value", "hoard"])
def test_amounts_hidden_when_viewer_cannot_see(card):
    assert "wm-ranked-value" not in _render(card, False)
    assert "wm-ranked-value" in _render(card, True)


@pytest.mark.parametrize("card", CARDS)
def test_empty_state_kept(card):
    html = _render(card, True, rows=[])
    assert "wm-ranked-row" not in html
    assert "empty" in html.lower()


def test_ranked_css_has_gap_and_rank_style():
    css = (settings.BASE_DIR / "static/css/areas/characters.css").read_text()
    assert ".wm-rank {" in css
    assert ".wm-ranked-row {" in css
    assert "column-gap: var(--wm-space-3)" in css


def test_ranked_name_never_splits_inside_a_word():
    css = (settings.BASE_DIR / "static/css/areas/characters.css").read_text()
    assert "overflow-wrap: anywhere" not in css.split(".wm-ranked-name")[1].split("}")[0]
    assert "minmax(min-content, 1fr)" in css

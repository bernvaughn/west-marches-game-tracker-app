"""The stats page folds later cards on a phone (U904)."""

import re

import pytest
from django.template.loader import render_to_string
from django.urls import reverse

pytestmark = [pytest.mark.story("U904"), pytest.mark.django_db]


def test_cards_after_the_third_are_folded(client, club, game_master, login):
    resp = login(game_master).get(reverse("characters:stats", args=[club.slug]))
    html = resp.content.decode()
    cards = re.findall(r'<div class="wm-card"([^>]*)>', html)
    titles = re.findall(r'<h2 class="wm-card-title">(.*?)</h2>', html)
    assert len(cards) > 3
    assert len(titles) == len(cards)
    assert all("data-wm-phone-fold" not in c for c in cards[:3])
    assert all("data-wm-phone-fold" in c for c in cards[3:])


def test_ranked_list_has_a_phone_row_limit():
    rows = [{"rank": i, "name": f"C{i}", "url": None, "amount": i} for i in range(1, 8)]
    html = render_to_string(
        "player_characters/stats/cards/_ranked_list.html",
        {"rows": rows, "value_key": "amount", "kind": "count", "show_values": True},
    )
    assert 'data-wm-phone-limit="5"' in html
    assert html.count("wm-ranked-row") == 7

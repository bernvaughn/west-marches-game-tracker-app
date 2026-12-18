"""Tests for the Wealth by level card (U183)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from items.models import Item
from ledger.models import LedgerEntry, LedgerLine
from player_characters.models import Character
from player_characters.stats import discover
from player_characters.stats.data import (
    coin_balances,
    counted_characters,
    item_values,
    stats_cache,
)
from player_characters.stats.viewer import request_viewer

pytestmark = [pytest.mark.story("U183"), pytest.mark.django_db]


# ---------------------------------------------------------------------------
# Helper to create a character with coins and items
# ---------------------------------------------------------------------------
def _make_char(club, owner, name, level, coins, items=None):
    """Create a character with ledger entries for coins and items."""
    char = Character.objects.create(club=club, owner=owner, name=name, level=level)
    entry = LedgerEntry.objects.create(club=club, character=char, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, coins=coins)
    if items:
        for item, qty in items.items():
            LedgerLine.objects.create(entry=entry, item=item, quantity=qty)
    return char


# ---------------------------------------------------------------------------
# build function tests
# ---------------------------------------------------------------------------
def test_wealth_by_level_averages(club, player, item):
    """Two level-3 characters give correct averages."""
    owner = Membership.objects.get(user=player, club=club)

    # Create a stacked item for testing
    stacked_item = Item.objects.create(
        club=club,
        name="Stacked Gem",
        is_stacked=True,
        unit_name="gem",
        value_cp=50,
        value_units=1,
    )

    # Level 3: two characters
    # Char 1: 1000 coins, 10 of item (value_cp=10), 100 of stacked_item
    # Char 2: 3000 coins, 30 of item, 300 of stacked_item
    _make_char(club, owner, "Rich3a", 3, 1000, {item: 10, stacked_item: 100})
    _make_char(club, owner, "Rich3b", 3, 3000, {item: 30, stacked_item: 300})

    # Level 5: two characters
    _make_char(club, owner, "Poor5a", 5, 500, {item: 5})
    _make_char(club, owner, "Poor5b", 5, 1500, {item: 15})

    with stats_cache():
        cards = discover(include_private=True)
        wealth_card = next(c for c in cards if c.key == "wealth_by_level")

        request = type("Request", (), {"user": player, "club": club, "membership": owner})()
        viewer = request_viewer(request)

        result = wealth_card.build(club, viewer)

    assert result is not None
    assert "rows" in result
    assert len(result["rows"]) == 2

    # Level 3: avg coins = (1000+3000)//2 = 2000
    # item fixture has value_cp=100
    # char1 item value = 10*100 + sale_price(stacked,100) = 1000 + 5000 = 6000
    # char2 item value = 30*100 + sale_price(stacked,300) = 3000 + 15000 = 18000
    # avg = (6000 + 18000) // 2 = 12000
    row3 = next(r for r in result["rows"] if r["level"] == 3)
    assert row3["count"] == 2
    assert row3["avg_coins"] == 2000
    assert row3["avg_item_value"] == 12000

    # Level 5: avg coins = (500+1500)//2 = 1000
    # avg item value = (5*100 + 15*100) // 2 = 1000
    row5 = next(r for r in result["rows"] if r["level"] == 5)
    assert row5["count"] == 2
    assert row5["avg_coins"] == 1000
    assert row5["avg_item_value"] == 1000


def test_wealth_by_level_single_character_dropped(club, player, item):
    """Level with only one character is excluded."""
    owner = Membership.objects.get(user=player, club=club)

    # Level 3: two characters (should appear)
    _make_char(club, owner, "L3a", 3, 1000, {item: 10})
    _make_char(club, owner, "L3b", 3, 2000, {item: 20})

    # Level 5: one character (should be dropped)
    _make_char(club, owner, "L5only", 5, 5000, {item: 50})

    # Level 7: three characters (should appear)
    _make_char(club, owner, "L7a", 7, 100, {})
    _make_char(club, owner, "L7b", 7, 200, {})
    _make_char(club, owner, "L7c", 7, 300, {})

    with stats_cache():
        cards = discover(include_private=True)
        wealth_card = next(c for c in cards if c.key == "wealth_by_level")

        request = type("Request", (), {"user": player, "club": club, "membership": owner})()
        viewer = request_viewer(request)

        result = wealth_card.build(club, viewer)

    assert result is not None
    levels = [r["level"] for r in result["rows"]]
    assert levels == [3, 7]  # Level 5 dropped
    assert all(r["count"] >= 2 for r in result["rows"])


def test_wealth_by_level_sorted_lowest_first(club, player, item):
    """Rows are sorted by level ascending."""
    owner = Membership.objects.get(user=player, club=club)

    _make_char(club, owner, "L10a", 10, 1000, {})
    _make_char(club, owner, "L10b", 10, 2000, {})
    _make_char(club, owner, "L1a", 1, 100, {})
    _make_char(club, owner, "L1b", 1, 200, {})
    _make_char(club, owner, "L5a", 5, 500, {})
    _make_char(club, owner, "L5b", 5, 600, {})

    with stats_cache():
        cards = discover(include_private=True)
        wealth_card = next(c for c in cards if c.key == "wealth_by_level")

        request = type("Request", (), {"user": player, "club": club, "membership": owner})()
        viewer = request_viewer(request)

        result = wealth_card.build(club, viewer)

    levels = [r["level"] for r in result["rows"]]
    assert levels == [1, 5, 10]


def test_wealth_by_level_none_level_skipped(club, player, item):
    """Characters with level=None are not included."""
    owner = Membership.objects.get(user=player, club=club)

    # Character with no level
    char_no_level = Character.objects.create(club=club, owner=owner, name="No Level", level=None)
    entry = LedgerEntry.objects.create(
        club=club, character=char_no_level, kind=LedgerEntry.Kind.AWARD
    )
    LedgerLine.objects.create(entry=entry, coins=10000)
    LedgerLine.objects.create(entry=entry, item=item, quantity=100)

    # Two level 3 characters
    _make_char(club, owner, "L3a", 3, 1000, {item: 10})
    _make_char(club, owner, "L3b", 3, 2000, {item: 20})

    with stats_cache():
        cards = discover(include_private=True)
        wealth_card = next(c for c in cards if c.key == "wealth_by_level")

        request = type("Request", (), {"user": player, "club": club, "membership": owner})()
        viewer = request_viewer(request)

        result = wealth_card.build(club, viewer)

    assert result is not None
    levels = [r["level"] for r in result["rows"]]
    assert levels == [3]  # No-level character ignored
    assert result["rows"][0]["count"] == 2


def test_wealth_by_level_averages_match_data_helpers(club, player, item):
    """Averages equal sum(coin_balances)/n and sum(item_values)/n from helpers."""
    owner = Membership.objects.get(user=player, club=club)

    stacked_item = Item.objects.create(
        club=club,
        name="Stacked Coin",
        is_stacked=True,
        unit_name="coin",
        value_cp=25,
        value_units=1,
    )

    # Level 2: three characters
    _make_char(club, owner, "L2a", 2, 100, {item: 5, stacked_item: 10})
    _make_char(club, owner, "L2b", 2, 200, {item: 10, stacked_item: 20})
    _make_char(club, owner, "L2c", 2, 300, {item: 15, stacked_item: 30})

    with stats_cache():
        # Get helper values
        coin_bal = coin_balances(club)
        item_val = item_values(club)

        # Compute expected manually
        l2_chars = [c for c in counted_characters(club) if c.level == 2]
        expected_avg_coins = sum(coin_bal[c.pk] for c in l2_chars) // len(l2_chars)
        expected_avg_items = sum(item_val[c.pk] for c in l2_chars) // len(l2_chars)

        # Get card result
        cards = discover(include_private=True)
        wealth_card = next(c for c in cards if c.key == "wealth_by_level")

        request = type("Request", (), {"user": player, "club": club, "membership": owner})()
        viewer = request_viewer(request)

        result = wealth_card.build(club, viewer)

    row = next(r for r in result["rows"] if r["level"] == 2)
    assert row["avg_coins"] == expected_avg_coins
    assert row["avg_item_value"] == expected_avg_items


def test_wealth_by_level_stacked_item_valued_via_helper(club, player, item):
    """Stacked item average matches item_values helper (not re-computed)."""
    owner = Membership.objects.get(user=player, club=club)

    stacked_item = Item.objects.create(
        club=club,
        name="Big Stack",
        is_stacked=True,
        unit_name="unit",
        value_cp=100,
        value_units=1,
    )

    _make_char(club, owner, "S1", 4, 0, {stacked_item: 10})
    _make_char(club, owner, "S2", 4, 0, {stacked_item: 20})

    with stats_cache():
        item_val = item_values(club)
        l4_chars = [c for c in counted_characters(club) if c.level == 4]
        expected_avg = sum(item_val[c.pk] for c in l4_chars) // len(l4_chars)

        cards = discover(include_private=True)
        wealth_card = next(c for c in cards if c.key == "wealth_by_level")

        request = type("Request", (), {"user": player, "club": club, "membership": owner})()
        viewer = request_viewer(request)

        result = wealth_card.build(club, viewer)

    row = next(r for r in result["rows"] if r["level"] == 4)
    assert row["avg_item_value"] == expected_avg


def test_wealth_by_level_dead_archived_other_club_excluded(club, other_club, player, item):
    """Dead, archived, and other-club characters do not affect averages."""
    owner = Membership.objects.get(user=player, club=club)
    other_owner = Membership.objects.create(
        user=User.objects.create_user("other@example.com", password="pw", display_name="Other"),
        club=other_club,
    )

    # Dead character in club (level 3, rich)
    dead = Character.objects.create(
        club=club, owner=owner, name="Dead Rich", level=3, died_on=timezone.localdate()
    )
    entry = LedgerEntry.objects.create(club=club, character=dead, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, coins=100000)
    LedgerLine.objects.create(entry=entry, item=item, quantity=1000)

    # Archived character in club (level 3, rich)
    archived = Character.objects.create(
        club=club, owner=owner, name="Archived Rich", level=3, archived_at=timezone.now()
    )
    entry = LedgerEntry.objects.create(club=club, character=archived, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, coins=50000)
    LedgerLine.objects.create(entry=entry, item=item, quantity=500)

    # Other club character (level 3, rich)
    other = Character.objects.create(club=other_club, owner=other_owner, name="Other Rich", level=3)
    entry = LedgerEntry.objects.create(
        club=other_club, character=other, kind=LedgerEntry.Kind.AWARD
    )
    LedgerLine.objects.create(entry=entry, coins=20000)
    LedgerLine.objects.create(entry=entry, item=item, quantity=200)

    # Two valid level 3 characters in club
    _make_char(club, owner, "Valid3a", 3, 1000, {item: 10})
    _make_char(club, owner, "Valid3b", 3, 3000, {item: 30})

    # Two valid level 5 characters in club
    _make_char(club, owner, "Valid5a", 5, 500, {item: 5})
    _make_char(club, owner, "Valid5b", 5, 1500, {item: 15})

    with stats_cache():
        cards = discover(include_private=True)
        wealth_card = next(c for c in cards if c.key == "wealth_by_level")

        request = type("Request", (), {"user": player, "club": club, "membership": owner})()
        viewer = request_viewer(request)

        result = wealth_card.build(club, viewer)

    # Only levels 3 and 5 should appear, with averages based on valid chars only
    levels = [r["level"] for r in result["rows"]]
    assert levels == [3, 5]

    row3 = next(r for r in result["rows"] if r["level"] == 3)
    assert row3["count"] == 2
    assert row3["avg_coins"] == 2000  # (1000+3000)//2
    # item fixture has value_cp=100
    # char1 item value = 10*100 = 1000
    # char2 item value = 30*100 = 3000
    # avg = (1000 + 3000) // 2 = 2000
    assert row3["avg_item_value"] == 2000


# ---------------------------------------------------------------------------
# Visibility tests (page integration)
# ---------------------------------------------------------------------------
def test_wealth_by_level_visibility_player(client, club, player, login, item):
    """Player can see the page and the card title; no per-character amounts in context."""
    owner = Membership.objects.get(user=player, club=club)

    # Create two level 3 characters
    _make_char(club, owner, "P1", 3, 1000, {item: 10})
    _make_char(club, owner, "P2", 3, 2000, {item: 20})
    _make_char(club, owner, "P3", 4, 1000, {item: 10})
    _make_char(club, owner, "P4", 4, 3000, {item: 20})

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    assert resp.status_code == 200
    assert b"Wealth by level" in resp.content
    assert b"Average coins and held item value" in resp.content

    # Verify card data in context: only rows, no per-character names/amounts
    # We check this by ensuring the card's build function returns only rows
    cards = discover(include_private=True)
    wealth_card = next(c for c in cards if c.key == "wealth_by_level")

    request = type("Request", (), {"user": player, "club": club, "membership": owner})()
    viewer = request_viewer(request)

    with stats_cache():
        result = wealth_card.build(club, viewer)

    assert result is not None
    assert "rows" in result
    # No row should have a 'name' or 'character' key
    for row in result["rows"]:
        assert "name" not in row
        assert "character" not in row
        # Only expected keys
        assert set(row.keys()) == {"level", "count", "avg_coins", "avg_item_value"}


def test_wealth_by_level_visibility_gm(client, club, game_master, login, item):
    """Game master can see the page and the card."""
    owner = Membership.objects.get(user=game_master, club=club)

    _make_char(club, owner, "GM1", 3, 1000, {item: 10})
    _make_char(club, owner, "GM2", 3, 2000, {item: 20})

    client = login(game_master)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    assert resp.status_code == 200
    assert b"Wealth by level" in resp.content


def test_wealth_by_level_empty_state_no_qualifying_levels(client, club, player, login):
    """When no level has >=2 characters, card shows empty state."""
    owner = Membership.objects.get(user=player, club=club)

    # Only one character per level
    Character.objects.create(club=club, owner=owner, name="Solo1", level=1)
    Character.objects.create(club=club, owner=owner, name="Solo2", level=2)
    Character.objects.create(club=club, owner=owner, name="Solo3", level=3)

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    assert resp.status_code == 200
    assert b"Wealth by level" in resp.content
    assert b"Compares average wealth at each level." in resp.content
    assert b"No data" not in resp.content


def test_wealth_by_level_query_bound(club, player, item, django_assert_max_num_queries):
    """build runs a fixed small number of queries within stats_cache scope."""
    owner = Membership.objects.get(user=player, club=club)

    # Create multiple characters across levels
    for i in range(10):
        level = (i % 4) + 1
        _make_char(club, owner, f"Char{i}", level, 100 * (i + 1), {item: i + 1})

    cards = discover(include_private=True)
    wealth_card = next(c for c in cards if c.key == "wealth_by_level")

    request = type("Request", (), {"user": player, "club": club, "membership": owner})()
    viewer = request_viewer(request)

    with stats_cache():
        with django_assert_max_num_queries(10):  # generous bound for fixed small number
            result = wealth_card.build(club, viewer)

    assert result is not None


# ---------------------------------------------------------------------------
# Registry discovery
# ---------------------------------------------------------------------------
def test_wealth_by_level_card_discovered():
    """Wealth by level card is discovered by the registry."""
    cards = discover(include_private=True)
    keys = {c.key for c in cards}
    assert "wealth_by_level" in keys

    wealth_card = next(c for c in cards if c.key == "wealth_by_level")
    assert wealth_card.title == "Wealth by level"
    assert wealth_card.audience == "all"
    assert wealth_card.position == 100
    assert wealth_card.template == "player_characters/stats/cards/wealth_by_level.html"


def test_wealth_by_level_not_private():
    """Wealth by level card is not private (no underscore prefix)."""
    cards = discover(include_private=False)
    keys = {c.key for c in cards}
    assert "wealth_by_level" in keys

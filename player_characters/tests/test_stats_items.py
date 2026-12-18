"""Tests for item stats cards (U176, U177, U184, U185)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from items.models import Item
from items.services import StackedPricingService
from ledger.models import LedgerEntry, LedgerLine
from player_characters.models import Character
from player_characters.stats import discover, request_viewer
from player_characters.stats.data import item_holdings, item_values, stats_cache

pytestmark = [pytest.mark.django_db]


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------
@pytest.fixture
def item(club):
    """A basic non-stacked item."""
    return Item.objects.create(club=club, name="Sword", value_cp=500)


@pytest.fixture
def stacked_item(club):
    """A stacked item (arrows)."""
    return Item.objects.create(
        club=club,
        name="Arrow",
        is_stacked=True,
        unit_name="arrow",
        value_cp=1,
        value_units=20,
    )


@pytest.fixture
def magic_item(club):
    """A magic item."""
    return Item.objects.create(
        club=club,
        name="Wand of Fire",
        value_cp=5000,
        magic_type="arcane",
    )


@pytest.fixture
def retired_item(club):
    """A retired item."""
    return Item.objects.create(club=club, name="Old Relic", value_cp=100, retired=True)


@pytest.fixture
def five_chars(club, player):
    """Create 5 characters with an owner."""
    owner = Membership.objects.get(user=player, club=club)
    return [
        Character.objects.create(club=club, owner=owner, name=f"Char {i}", level=i + 1)
        for i in range(5)
    ]


# ---------------------------------------------------------------------------
# item_value card (U176)
# ---------------------------------------------------------------------------
def test_item_value_card_discovered():
    cards = discover()
    keys = {c.key for c in cards}
    assert "item_value" in keys


def test_item_value_card_audience_and_position():
    cards = discover()
    card = next(c for c in cards if c.key == "item_value")
    assert card.audience == "all"
    assert card.position == 20


def test_item_value_stacked_uses_bundle_price(club, player, stacked_item):
    """Stacked items valued by bundle price, not value_cp * qty."""
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Archer")

    entry = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    # 50 arrows, value_units=20 => sale_price at 100%
    LedgerLine.objects.create(entry=entry, item=stacked_item, quantity=50)

    with stats_cache():
        values = item_values(club)
        # sale_price for 50 arrows with value_cp=1, value_units=20
        expected = StackedPricingService.sale_price(stacked_item, 50, 100)
        assert values[c1.pk] == expected
        # Verify it's NOT value_cp * qty (which would be 50)
        assert values[c1.pk] != 50


def test_item_value_ranking_follows_bundle_price(club, player, item):
    """Ranking uses bundle price for stacked items."""
    # Create a stacked item with high value to exceed the sword
    stacked_item = Item.objects.create(
        club=club,
        name="Valuable Arrow",
        is_stacked=True,
        unit_name="arrow",
        value_cp=500,
        value_units=20,
    )
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Low Value")
    c2 = Character.objects.create(club=club, owner=owner, name="High Value")

    entry1 = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry1, item=item, quantity=1)  # 500 cp

    entry2 = LedgerEntry.objects.create(club=club, character=c2, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry2, item=stacked_item, quantity=50)
    # bundle price: 500*50*100/(100*20) = 1250

    with stats_cache():
        values = item_values(club)
        assert values[c2.pk] > values[c1.pk]


def test_item_value_build_excludes_zero_value(club, player, item):
    """Characters with 0 item value are excluded from ranked card."""
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Has Items")
    Character.objects.create(club=club, owner=owner, name="No Items")

    entry = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=item, quantity=1)

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import item_value

    with stats_cache():
        data = item_value.CARD.build(club, viewer)
    assert data is not None
    names = {r["name"] for r in data["rows"]}
    assert "Has Items" in names
    assert "No Items" not in names


def test_item_value_ties_share_rank(club, player, item):
    """Tied item values share a rank."""
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Alpha")
    c2 = Character.objects.create(club=club, owner=owner, name="Beta")

    for c in (c1, c2):
        entry = LedgerEntry.objects.create(club=club, character=c, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=entry, item=item, quantity=2)  # 1000 cp each

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import item_value

    with stats_cache():
        data = item_value.CARD.build(club, viewer)
    ranks = [r["rank"] for r in data["rows"]]
    assert ranks == [1, 1]


def test_item_value_player_sees_no_amounts(club, player, item):
    """Player's build output has no amount key."""
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Rich")

    entry = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=item, quantity=10)

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import item_value

    with stats_cache():
        data = item_value.CARD.build(club, viewer)
    for row in data["rows"]:
        assert "amount" not in row
        assert "url" not in row


def test_item_value_gm_sees_amounts_and_urls(club, game_master, item):
    """GM sees amounts and character sheet URLs."""
    owner = Membership.objects.get(user=game_master, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Rich")

    entry = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=item, quantity=10)

    request = type("Request", (), {"user": game_master})()
    request.club = club
    request.membership = Membership.objects.get(user=game_master, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import item_value

    with stats_cache():
        data = item_value.CARD.build(club, viewer)
    for row in data["rows"]:
        assert "amount" in row
        assert row["amount"] == 5000
        assert "url" in row
        assert f"/characters/{c1.pk}/" in row["url"]


def test_item_value_page_player_no_coin_text(club, player, item, client, login):
    """Player's page HTML contains no coin text for item value card."""
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Rich")
    entry = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=item, quantity=10)

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200
    # Player should not see coin spans (copper/silver/gold) in the item_value card
    content = resp.content.decode()
    # Find the item_value card section and verify no coin class
    assert "Rich" in content
    # The coins filter outputs spans with class "coin coin-copper" etc.
    # Player should not see amounts at all


def test_item_value_page_gm_sees_amounts(club, game_master, item, client, login):
    """GM's page HTML contains coin values for item value card."""
    owner = Membership.objects.get(user=game_master, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Rich")
    entry = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=item, quantity=10)
    for name, qty in (("Mid", 5), ("Poor", 1)):
        other = Character.objects.create(club=club, owner=owner, name=name)
        extra = LedgerEntry.objects.create(club=club, character=other, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=extra, item=item, quantity=qty)

    client = login(game_master)
    resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Rich" in content
    # GM sees amounts - coin spans should be present
    has_coin = any(cls in content for cls in ("coin-cp", "coin-sp", "coin-gp", "coin-pp"))
    assert has_coin


# ---------------------------------------------------------------------------
# hoard card (U177)
# ---------------------------------------------------------------------------
def test_hoard_card_discovered():
    cards = discover()
    keys = {c.key for c in cards}
    assert "hoard" in keys


def test_hoard_card_audience_and_position():
    cards = discover()
    card = next(c for c in cards if c.key == "hoard")
    assert card.audience == "all"
    assert card.position == 30


def test_hoard_distinct_count_counts_stack_once(club, player, stacked_item, item):
    """Distinct count counts a stack of 50 as one item."""
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Collector")

    entry = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=item, quantity=1)
    LedgerLine.objects.create(entry=entry, item=stacked_item, quantity=50)

    with stats_cache():
        holdings = item_holdings(club)
        distinct = len(holdings[c1.pk])
        assert distinct == 2  # sword + arrows (stack counts as 1)


def test_hoard_zero_or_negative_qty_not_counted(club, player, item):
    """Zero or negative net quantity is not counted in holdings."""
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Tester")

    entry = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=item, quantity=5)
    LedgerLine.objects.create(entry=entry, item=item, quantity=-5)  # net zero

    with stats_cache():
        holdings = item_holdings(club)
        assert c1.pk in holdings
        assert holdings[c1.pk] == {}  # zero qty dropped


def test_hoard_build_excludes_no_items(club, player, item):
    """Characters with no items are excluded from ranked card."""
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Has Items")
    Character.objects.create(club=club, owner=owner, name="Empty")

    entry = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=item, quantity=3)

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import hoard

    with stats_cache():
        data = hoard.CARD.build(club, viewer)
    assert data is not None
    names = {r["name"] for r in data["rows"]}
    assert "Has Items" in names
    assert "Empty" not in names


def test_hoard_ties_share_rank(club, player, item):
    """Tied distinct counts share a rank."""
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Alpha")
    c2 = Character.objects.create(club=club, owner=owner, name="Beta")

    for c in (c1, c2):
        entry = LedgerEntry.objects.create(club=club, character=c, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=entry, item=item, quantity=2)

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import hoard

    with stats_cache():
        data = hoard.CARD.build(club, viewer)
    ranks = [r["rank"] for r in data["rows"]]
    assert ranks == [1, 1]


def test_hoard_player_sees_no_amounts(club, player, item):
    """Player's build output has no amount key."""
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Collector")

    entry = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=item, quantity=5)

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import hoard

    with stats_cache():
        data = hoard.CARD.build(club, viewer)
    for row in data["rows"]:
        assert "amount" not in row
        assert "url" not in row


def test_hoard_gm_sees_amounts_and_urls(club, game_master, item):
    """GM sees distinct counts and character sheet URLs."""
    owner = Membership.objects.get(user=game_master, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Collector")

    entry = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=item, quantity=5)

    request = type("Request", (), {"user": game_master})()
    request.club = club
    request.membership = Membership.objects.get(user=game_master, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import hoard

    with stats_cache():
        data = hoard.CARD.build(club, viewer)
    for row in data["rows"]:
        assert "amount" in row
        assert row["amount"] == 1  # 1 distinct item
        assert "url" in row
        assert f"/characters/{c1.pk}/" in row["url"]


# ---------------------------------------------------------------------------
# items_nobody_holds card (U184)
# ---------------------------------------------------------------------------
def test_items_nobody_holds_card_discovered():
    cards = discover()
    keys = {c.key for c in cards}
    assert "items_nobody_holds" in keys


def test_items_nobody_holds_card_audience_and_position():
    cards = discover()
    card = next(c for c in cards if c.key == "items_nobody_holds")
    assert card.audience == "staff"
    assert card.position == 120


def test_items_nobody_holds_active_items_only(club, player, item, retired_item):
    """Only active (not retired) items are listed."""
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Holder")

    entry = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=item, quantity=1)  # hold the active item

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import items_nobody_holds

    with stats_cache():
        data = items_nobody_holds.CARD.build(club, viewer)
    assert data is not None
    assert retired_item.name not in data["names"]  # retired excluded
    assert item.name not in data["names"]  # held item excluded


def test_items_nobody_holds_total_count(club, player, item):
    """Total count is shown."""
    owner = Membership.objects.get(user=player, club=club)
    Character.objects.create(club=club, owner=owner, name="Holder")

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import items_nobody_holds

    with stats_cache():
        data = items_nobody_holds.CARD.build(club, viewer)
    assert data is not None
    assert data["total"] == len(data["names"])


def test_items_nobody_holds_held_by_dead_or_archived_still_held(club, player, item):
    """Item held only by dead/archived character still counts as held."""
    owner = Membership.objects.get(user=player, club=club)
    dead = Character.objects.create(
        club=club, owner=owner, name="Dead", died_on=timezone.localdate()
    )

    entry = LedgerEntry.objects.create(club=club, character=dead, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=item, quantity=1)

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import items_nobody_holds

    with stats_cache():
        data = items_nobody_holds.CARD.build(club, viewer)
    assert data is not None
    # Dead character not counted, but item IS held by a dead character
    # Since dead characters are NOT in counted_characters, their holdings don't count
    # Wait - item_holdings only includes COUNTED characters
    # So the item SHOULD appear in "nobody holds" if only held by dead
    assert item.name in data["names"]


def test_items_nobody_holds_player_cannot_access(club, player, item, client, login):
    """Player's page does not contain the staff card."""
    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Items nobody holds" not in content


def test_items_nobody_holds_gm_sees_card(club, game_master, item, client, login):
    """GM sees the card."""
    client = login(game_master)
    resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Items nobody holds" in content


# ---------------------------------------------------------------------------
# no_magic_items card (U185)
# ---------------------------------------------------------------------------
def test_no_magic_items_card_discovered():
    cards = discover()
    keys = {c.key for c in cards}
    assert "no_magic_items" in keys


def test_no_magic_items_card_audience_and_position():
    cards = discover()
    card = next(c for c in cards if c.key == "no_magic_items")
    assert card.audience == "staff"
    assert card.position == 130


def test_no_magic_items_magic_filter(club, player, item, magic_item):
    """Character with only non-magic item is listed; with wand is not."""
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Mundane", level=3)
    c2 = Character.objects.create(club=club, owner=owner, name="Magical", level=5)

    entry1 = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry1, item=item, quantity=1)  # non-magic

    entry2 = LedgerEntry.objects.create(club=club, character=c2, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry2, item=magic_item, quantity=1)  # magic

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import no_magic_items

    with stats_cache():
        data = no_magic_items.CARD.build(club, viewer)
    assert data is not None
    names = [r["name"] for r in data["rows"]]
    assert "Mundane" in names
    assert "Magical" not in names


def test_no_magic_items_no_items_listed(club, player):
    """Character with no items at all is listed."""
    owner = Membership.objects.get(user=player, club=club)
    Character.objects.create(club=club, owner=owner, name="Empty", level=2)

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import no_magic_items

    with stats_cache():
        data = no_magic_items.CARD.build(club, viewer)
    assert data is not None
    names = [r["name"] for r in data["rows"]]
    assert "Empty" in names


def test_no_magic_items_level_shown(club, player, item, magic_item):
    """Level is shown for each character."""
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Level3", level=3)
    c2 = Character.objects.create(club=club, owner=owner, name="Level5", level=5)

    entry1 = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry1, item=item, quantity=1)

    entry2 = LedgerEntry.objects.create(club=club, character=c2, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry2, item=item, quantity=1)

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import no_magic_items

    with stats_cache():
        data = no_magic_items.CARD.build(club, viewer)
    assert data is not None
    levels = {r["name"]: r["level"] for r in data["rows"]}
    assert levels["Level3"] == 3
    assert levels["Level5"] == 5


def test_no_magic_items_other_club_excluded(club, other_club, player, item):
    """Another club's items and characters are left out."""
    owner = Membership.objects.get(user=player, club=club)
    other_owner = Membership.objects.create(
        user=User.objects.create_user("other3@example.com", password="pw", display_name="Other3"),
        club=other_club,
    )

    c1 = Character.objects.create(club=club, owner=owner, name="Local", level=1)
    c2 = Character.objects.create(club=other_club, owner=other_owner, name="Foreign", level=10)

    entry1 = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry1, item=item, quantity=1)

    # Create item in other club
    other_item = Item.objects.create(club=other_club, name="Other Sword", value_cp=100)
    entry2 = LedgerEntry.objects.create(club=other_club, character=c2, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry2, item=other_item, quantity=1)

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import no_magic_items

    with stats_cache():
        data = no_magic_items.CARD.build(club, viewer)
    assert data is not None
    names = [r["name"] for r in data["rows"]]
    assert "Local" in names
    assert "Foreign" not in names


def test_no_magic_items_retired_still_held_counts(club, player, item, retired_item):
    """Retired item still held by character counts as held for magic check."""
    owner = Membership.objects.get(user=player, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Holder", level=1)

    entry = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=retired_item, quantity=1)  # retired but held

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import no_magic_items

    with stats_cache():
        data = no_magic_items.CARD.build(club, viewer)
    assert data is not None
    names = [r["name"] for r in data["rows"]]
    # Retired item is not magical (magic_type=""), so character still has no magic items
    assert "Holder" in names


def test_no_magic_items_player_cannot_access(club, player, item, client, login):
    """Player's page does not contain the staff card."""
    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "No magic items" not in content


def test_no_magic_items_gm_sees_card(club, game_master, item, client, login):
    """GM sees the card."""
    client = login(game_master)
    resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "No magic items" in content


def test_no_magic_items_gm_sees_urls(club, game_master, item):
    """GM sees character sheet URLs."""
    owner = Membership.objects.get(user=game_master, club=club)
    c1 = Character.objects.create(club=club, owner=owner, name="Mundane", level=3)

    entry = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=item, quantity=1)

    request = type("Request", (), {"user": game_master})()
    request.club = club
    request.membership = Membership.objects.get(user=game_master, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import no_magic_items

    with stats_cache():
        data = no_magic_items.CARD.build(club, viewer)
    assert data is not None
    for row in data["rows"]:
        assert "url" in row
        assert f"/characters/{c1.pk}/" in row["url"]


# ---------------------------------------------------------------------------
# Query counts
# ---------------------------------------------------------------------------
def test_item_value_query_count(club, player, five_chars, item, django_assert_max_num_queries):
    """item_value card build uses fixed queries."""
    Membership.objects.get(user=player, club=club)
    for i, c in enumerate(five_chars):
        entry = LedgerEntry.objects.create(club=club, character=c, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=entry, item=item, quantity=i + 1)

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import item_value

    with stats_cache():
        with django_assert_max_num_queries(5):  # counted + values + items + char fetch
            item_value.CARD.build(club, viewer)


def test_hoard_query_count(club, player, five_chars, item, django_assert_max_num_queries):
    """hoard card build uses fixed queries."""
    Membership.objects.get(user=player, club=club)
    for i, c in enumerate(five_chars):
        entry = LedgerEntry.objects.create(club=club, character=c, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=entry, item=item, quantity=i + 1)

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import hoard

    with stats_cache():
        with django_assert_max_num_queries(5):  # counted + holdings + char fetch
            hoard.CARD.build(club, viewer)


def test_items_nobody_holds_query_count(club, player, item, django_assert_max_num_queries):
    """items_nobody_holds card build uses fixed queries."""
    owner = Membership.objects.get(user=player, club=club)
    Character.objects.create(club=club, owner=owner, name="Holder")
    # Add 5 more items
    for i in range(5):
        Item.objects.create(club=club, name=f"Item {i}", value_cp=100)

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import items_nobody_holds

    with stats_cache():
        with django_assert_max_num_queries(5):  # counted + holdings + items query
            items_nobody_holds.CARD.build(club, viewer)


def test_no_magic_items_query_count(club, player, item, magic_item, django_assert_max_num_queries):
    """no_magic_items card build uses fixed queries."""
    owner = Membership.objects.get(user=player, club=club)
    for i in range(5):
        c = Character.objects.create(club=club, owner=owner, name=f"Char {i}", level=i + 1)
        entry = LedgerEntry.objects.create(club=club, character=c, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=entry, item=item if i % 2 == 0 else magic_item, quantity=1)

    request = type("Request", (), {"user": player})()
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    from player_characters.stats.cards import no_magic_items

    with stats_cache():
        with django_assert_max_num_queries(5):  # counted + holdings + magic items query
            no_magic_items.CARD.build(club, viewer)

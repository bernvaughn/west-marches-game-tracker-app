"""Paging and filtering for the MCP read lists.

Tests go through the real MCP entry point (the /mcp endpoint) so the JSON
schema, clamping and paged results are exercised the way an agent sees them.
"""

import pytest

from agent_access.mcp.limits import MAGIC_TYPES, MAX_LIMIT, RARITIES
from agent_access.mcp.paging import clamp_page, paginate_list
from agent_access.mcp.server import ToolError
from agent_access.mcp.tools_describe import describe_mcp
from agent_access.mcp.tools_lookup import search_items
from agent_access.models import ProposedChange
from agent_access.site_features import search_all
from items.models import Item
from items.tests.factories import add_slot
from quests.models import Quest

pytestmark = [pytest.mark.django_db]


class MockContext:
    def __init__(self, connection, club, user):
        self.connection = connection
        self.club = club
        self.user = user


def _make_context(gm_connection):
    connection, _secret = gm_connection
    return MockContext(connection, connection.club, connection.user)


def sc(mcp, secret, tool, **args):
    status, result = mcp(secret, tool, **args)
    assert status == 200 and not result.get("isError"), result
    return result["structuredContent"]


_RESULT_KEY = {
    "search_items": "items",
    "list_quests": "quests",
    "list_proposed_changes": "proposed_changes",
    "search_site_features": "results",
}


def _all_pages(mcp, secret, tool, page_size=25, **fixed_args):
    """Page through every matching row and return the collected rows."""
    rows = []
    offset = 0
    while True:
        data = sc(mcp, secret, tool, limit=page_size, offset=offset, **fixed_args)
        assert set(data) >= {"total", "has_more", "offset", "limit"}
        assert data["offset"] == offset
        assert data["limit"] == min(page_size, MAX_LIMIT)
        page = data[_RESULT_KEY[tool]]
        rows.extend(page)
        if not data.get("has_more"):
            assert data["total"] == len(rows), (tool, data["total"], len(rows))
            break
        assert data["has_more"] is True
        offset += data["limit"]
        if offset > 5000:
            raise AssertionError("paging did not terminate")
    return rows


# ---------------------------------------------------------------- paging helper


def test_clamp_page_clamps_limit_and_offset():
    limit, offset = clamp_page(500, -5)
    assert limit == MAX_LIMIT
    assert offset == 0
    limit, offset = clamp_page(0, 0)
    assert limit == 1
    limit, offset = clamp_page(10, 3)
    assert (limit, offset) == (10, 3)


def test_clamp_page_refuses_non_int_offset():
    with pytest.raises(ToolError) as exc:
        clamp_page(10, "2")
    assert "offset must be an integer" in str(exc.value)
    with pytest.raises(ToolError):
        clamp_page(10, True)


def test_paginate_list_past_end_and_negative_offset():
    seq = list(range(10))
    rows, meta = paginate_list(seq, 4, 0)
    assert rows == [0, 1, 2, 3] and meta["total"] == 10 and meta["has_more"] is True
    rows, meta = paginate_list(seq, 4, 8)
    assert rows == [8, 9] and meta["has_more"] is False
    rows, meta = paginate_list(seq, 4, 100)
    assert rows == [] and meta["total"] == 10 and meta["has_more"] is False
    rows_a, _ = paginate_list(seq, 4, -3)
    rows_b, _ = paginate_list(seq, 4, 0)
    assert rows_a == rows_b  # negative offset acts as 0


# ---------------------------------------------------------- search_items paging


def test_search_items_pages_to_end(mcp, gm_connection, club):
    secret = gm_connection[1]
    Item.objects.bulk_create(Item(club=club, name=f"Item {n:03d}", value_cp=n) for n in range(205))
    Item.objects.bulk_create(Item(club=club, name="Same Name", value_cp=1) for _ in range(25))
    total = Item.objects.for_club(club).count()

    rows = _all_pages(mcp, secret, "search_items", page_size=100)
    assert len(rows) == total
    assert len({r["id"] for r in rows}) == total  # no duplicates, even for Same Name
    assert [(r["name"], r["id"]) for r in rows] == sorted(
        (r["name"], r["id"]) for r in rows
    )  # stable: name, then id

    # Stable order: name, then id. The Same Name block stays contiguous.
    same = [r for r in rows if r["name"] == "Same Name"]
    assert len(same) == 25
    assert [r["id"] for r in same] == sorted(r["id"] for r in same)


def test_search_items_pages_with_filter(mcp, gm_connection, club):
    secret = gm_connection[1]
    Item.objects.bulk_create(
        Item(club=club, name=f"Rare Sword {n:03d}", rarity="rare", value_cp=500) for n in range(150)
    )
    Item.objects.create(club=club, name="Common Dagger", rarity="common", value_cp=50)

    rows = _all_pages(mcp, secret, "search_items", page_size=100, rarity="rare")
    assert len(rows) == 150
    assert all(r["rarity"] == "rare" for r in rows)
    assert {r["name"] for r in rows} == {f"Rare Sword {n:03d}" for n in range(150)}


def test_search_items_offset_semantics(mcp, gm_connection, club):
    secret = gm_connection[1]
    Item.objects.bulk_create(Item(club=club, name=f"Item {n:03d}") for n in range(60))

    first = sc(mcp, secret, "search_items", limit=25)["items"]
    again = sc(mcp, secret, "search_items", limit=25, offset=0)["items"]
    assert [r["id"] for r in first] == [r["id"] for r in again]

    neg = sc(mcp, secret, "search_items", limit=25, offset=-5)["items"]
    assert [r["id"] for r in neg] == [r["id"] for r in first]

    past = sc(mcp, secret, "search_items", limit=25, offset=1000)["items"]
    assert past == []
    data = sc(mcp, secret, "search_items", limit=25, offset=1000)
    assert data["total"] == 60
    assert data["has_more"] is False
    assert data["offset"] == 1000 and data["limit"] == 25

    last = sc(mcp, secret, "search_items", limit=25, offset=50)["items"]
    assert len(last) == 10
    assert sc(mcp, secret, "search_items", limit=25, offset=75)["items"] == []
    data = sc(mcp, secret, "search_items", limit=25, offset=50)
    assert data["has_more"] is False


def test_search_items_limit_clamp_still_works(mcp, gm_connection, club):
    secret = gm_connection[1]
    Item.objects.bulk_create(Item(club=club, name=f"Item {n:03d}") for n in range(105))
    assert len(sc(mcp, secret, "search_items", limit=500)["items"]) == MAX_LIMIT
    assert len(sc(mcp, secret, "search_items", limit=0)["items"]) == 1
    assert len(sc(mcp, secret, "search_items", limit=3)["items"]) == 3


# ------------------------------------------------------------------- quests


def test_list_quests_pages_to_end(mcp, gm_connection, club):
    secret = gm_connection[1]
    Quest.objects.bulk_create(Quest(club=club, name=f"Quest {n:03d}") for n in range(130))
    total = Quest.objects.for_club(club).count()
    rows = _all_pages(mcp, secret, "list_quests", page_size=100)
    assert len(rows) == total
    assert len({r["id"] for r in rows}) == total


# -------------------------------------------------------- proposed changes


def test_list_proposed_changes_pages_to_end(mcp, gm_connection, club):
    secret = gm_connection[1]
    connection = gm_connection[0]
    ProposedChange.objects.bulk_create(
        ProposedChange(
            club=club,
            connection=connection,
            kind="item_create",
            payload={"name": f"Proposal {n:03d}"},
            status=ProposedChange.Status.PENDING,
        )
        for n in range(120)
    )
    rows = _all_pages(mcp, secret, "list_proposed_changes", page_size=100, status="all")
    assert len(rows) == 120
    assert len({r["proposed_change_id"] for r in rows}) == 120
    # Order: -created, -pk (ties break by id descending)
    created_pairs = [(r["created"], r["proposed_change_id"]) for r in rows]
    assert created_pairs == sorted(created_pairs, reverse=True)


# -------------------------------------------------------- site features


def test_search_site_features_pages_to_end(mcp, gm_connection):
    secret = gm_connection[1]
    expected = search_all()
    rows = _all_pages(mcp, secret, "search_site_features", page_size=20)
    # Paging reassembles the full list, in order, with nothing repeated or dropped.
    assert rows == expected
    kinds = {r["kind"] for r in rows}
    assert "story" in kinds and "tool" in kinds


# ------------------------------------------------------- search_items filters


def test_search_items_filters(mcp, gm_connection, club):
    secret = gm_connection[1]
    Item.objects.create(
        club=club,
        name="Rare Sword",
        rarity="rare",
        magic_type="weapon",
        value_cp=1000,
        weight_hundredth_lb=500,
    )
    Item.objects.create(
        club=club,
        name="Rare Ring",
        rarity="rare",
        magic_type="ring",
        value_cp=2000,
        weight_hundredth_lb=None,
    )
    Item.objects.create(
        club=club, name="Common Dagger", rarity="common", value_cp=300, weight_hundredth_lb=None
    )
    Item.objects.create(
        club=club,
        name="Common Wand",
        rarity="common",
        magic_type="wand",
        value_cp=700,
        weight_hundredth_lb=125,
    )

    def total(**filters):
        return sc(mcp, secret, "search_items", **filters)["total"]

    assert total(rarity="rare") == 2
    assert total(magic_type="wand") == 1
    assert total(min_value_cp=500) == 3
    assert total(max_value_cp=500) == 1  # Common Dagger
    assert total(min_value_cp=500, max_value_cp=1500) == 2  # Rare Sword, Common Wand
    assert total(no_weight=True) == 2
    assert total(query="rare", rarity="rare") == 2
    assert total(query="sword", rarity="common") == 0
    assert total() == 4


def test_search_items_total_follows_filters_across_pages(mcp, gm_connection, club):
    secret = gm_connection[1]
    Item.objects.bulk_create(
        Item(
            club=club, name=f"Potion {n:03d}", rarity="uncommon", magic_type="potion", value_cp=100
        )
        for n in range(40)
    )
    data = sc(mcp, secret, "search_items", rarity="uncommon", magic_type="potion", limit=25)
    assert data["total"] == 40
    assert data["has_more"] is True
    rows = _all_pages(
        mcp, secret, "search_items", page_size=25, rarity="uncommon", magic_type="potion"
    )
    assert len(rows) == 40


def test_search_items_bad_rarity_names_allowed(mcp, gm_connection):
    ctx = _make_context(gm_connection)
    with pytest.raises(ToolError) as exc:
        search_items(ctx, rarity="bogus")
    text = str(exc.value)
    assert "rarity must be one of:" in text
    for value in RARITIES:
        assert value in text, f"{value!r} missing from {text!r}"


def test_search_items_bad_magic_type_names_allowed(mcp, gm_connection):
    ctx = _make_context(gm_connection)
    with pytest.raises(ToolError) as exc:
        search_items(ctx, magic_type="bogus")
    text = str(exc.value)
    assert "magic_type must be one of:" in text
    for value in MAGIC_TYPES:
        assert value in text, f"{value!r} missing from {text!r}"


def test_search_items_value_range_errors(mcp, gm_connection):
    ctx = _make_context(gm_connection)
    with pytest.raises(ToolError) as exc:
        search_items(ctx, min_value_cp=-1)
    assert "min_value_cp must be 0 or more" in str(exc.value)
    with pytest.raises(ToolError) as exc:
        search_items(ctx, max_value_cp=-5)
    assert "max_value_cp must be 0 or more" in str(exc.value)
    with pytest.raises(ToolError) as exc:
        search_items(ctx, min_value_cp=1000, max_value_cp=100)
    assert "min_value_cp cannot be greater than max_value_cp" in str(exc.value)


def test_search_items_other_club_items_never_appear(mcp, gm_connection, club, other_club):
    secret = gm_connection[1]
    Item.objects.create(club=club, name="Local Item", value_cp=10)
    Item.objects.create(club=other_club, name="Foreign Item", value_cp=10)
    data = sc(mcp, secret, "search_items")
    assert {r["name"] for r in data["items"]} == {"Local Item"}


# ------------------------------------------------------------------ compact


def test_search_items_compact_mode(mcp, gm_connection, club, make_container):
    secret = gm_connection[1]
    container = make_container(club, name="Mystery Box", weight_hundredth_lb=None)
    gem = Item.objects.create(club=club, name="Gem", value_cp=50)
    add_slot(container, [gem], unknown=True)

    Item.objects.create(
        club=club,
        name="Rare Sword",
        rarity="rare",
        magic_type="weapon",
        value_cp=1000,
        weight_hundredth_lb=500,
    )

    data = sc(mcp, secret, "search_items", compact=True)
    # Mystery Box, Gem and Rare Sword are all catalogue items in this club.
    assert data["total"] == 3
    for row in data["items"]:
        assert set(row) == {"id", "name", "value_cp", "value", "rarity", "weight"}, row
        assert "gm_details" not in row and "loot" not in row and "description" not in row
    sword = next(r for r in data["items"] if r["name"] == "Rare Sword")
    assert sword == {
        "id": sword["id"],
        "name": "Rare Sword",
        "value_cp": 1000,
        "value": "10 gp",
        "rarity": "rare",
        "weight": "5.0 lb",
    }
    box = next(r for r in data["items"] if r["name"] == "Mystery Box")
    assert box["weight"] == "not listed"


def test_search_items_default_mode_masks_unknown_loot(mcp, gm_connection, club, make_container):
    secret = gm_connection[1]
    container = make_container(club, name="Mystery Box")
    gem = Item.objects.create(club=club, name="Gem", value_cp=50)
    add_slot(container, [gem], unknown=True)

    row = sc(mcp, secret, "search_items", query="Mystery Box")["items"][0]
    assert row["loot"][0]["label"] == "???"
    assert row["loot"][0]["unknown"] is True
    assert row["gm_details"] == ""


# ----------------------------------------------------------- describe_mcp


def test_describe_mcp_paging_rule_and_fields(gm_connection):
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)
    assert "paging_rule" in result and "offset += limit" in result["paging_rule"]

    tools = {t["name"]: t for t in result["tools"]}
    fields = {f["name"]: f for f in tools["search_items"]["fields"]}
    for name in (
        "offset",
        "rarity",
        "magic_type",
        "min_value_cp",
        "max_value_cp",
        "no_weight",
        "compact",
    ):
        assert name in fields, name
    assert fields["offset"]["default"] == 0
    assert fields["compact"]["default"] is False
    assert fields["limit"]["default"] == 25

    fields = {f["name"]: f for f in tools["list_quests"]["fields"]}
    assert fields["offset"]["default"] == 0
    fields = {f["name"]: f for f in tools["list_proposed_changes"]["fields"]}
    assert fields["offset"]["default"] == 0
    fields = {f["name"]: f for f in tools["search_site_features"]["fields"]}
    assert fields["offset"]["default"] == 0

"""Tests for the coin range on the MCP read path and review pages.

All proposals are built directly from raw payloads (no validator, no change-kind
edit), mirroring ``test_item_preview.py``.
"""

import pytest
from django.urls import reverse

from agent_access.field_help import FIELD_HELP, UNITS, field_help, field_label, field_unit
from agent_access.models import ProposedChange
from agent_access.summary import change_summary
from items.models import Item

pytestmark = [pytest.mark.django_db]


def sc(mcp, secret, tool, **args):
    status, result = mcp(secret, tool, **args)
    assert status == 200 and not result.get("isError")
    return result["structuredContent"]


# ---------------------------------------------------------------------------
# MCP lookup: search_items and get_item
# ---------------------------------------------------------------------------


def test_search_items_returns_coin_range(mcp, gm_connection, club):
    """search_items returns the coin fields plus formatted text beside the number."""
    secret = gm_connection[1]
    Item.objects.create(
        club=club,
        name="Coin Bag",
        is_container=True,
        coins_min_cp=500,
        coins_max_cp=5000,
        coins_round_cp=25,
    )
    Item.objects.create(club=club, name="Plain Item", value_cp=100)

    rows = sc(mcp, secret, "search_items")["items"]
    bag = next(r for r in rows if r["name"] == "Coin Bag")
    assert bag["coins_min_cp"] == 500
    assert bag["coins_max_cp"] == 5000
    assert bag["coins_round_cp"] == 25
    assert bag["coin_range"] == "5 gp to 50 gp, rounded to 2 sp 5 cp"
    assert bag["coins_min"] == "5 gp"
    assert bag["coins_max"] == "50 gp"
    assert bag["coins_round"] == "2 sp 5 cp"

    plain = next(r for r in rows if r["name"] == "Plain Item")
    assert plain["coins_min_cp"] is None
    assert plain["coins_max_cp"] is None
    assert plain["coins_round_cp"] is None
    assert plain["coin_range"] == ""
    assert plain["coins_min"] is None
    assert plain["coins_max"] is None
    assert plain["coins_round"] is None


def test_get_item_returns_coin_range(mcp, gm_connection, club):
    """get_item returns the same coin fields; range never GM-masked."""
    secret = gm_connection[1]
    bag = Item.objects.create(
        club=club,
        name="Coin Bag",
        is_container=True,
        coins_min_cp=500,
        coins_max_cp=5000,
        coins_round_cp=25,
    )

    data = sc(mcp, secret, "get_item", item_id=bag.pk)
    assert data["coins_min_cp"] == 500
    assert data["coins_max_cp"] == 5000
    assert data["coins_round_cp"] == 25
    assert data["coin_range"] == "5 gp to 50 gp, rounded to 2 sp 5 cp"
    assert data["coins_min"] == "5 gp"
    assert data["coins_max"] == "50 gp"
    assert data["coins_round"] == "2 sp 5 cp"


# ---------------------------------------------------------------------------
# Preview page (review)
# ---------------------------------------------------------------------------


def _make_change(club, gm_connection, kind, payload, before=None, status="pending"):
    conn, _ = gm_connection
    return ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind=kind,
        payload=payload,
        before=before or {},
        status=status,
    )


def test_item_create_preview_shows_coin_range(club_admin, club, login, gm_connection):
    """Item create with a coin range shows the proposal line."""
    change = _make_change(
        club,
        gm_connection,
        "item_create",
        {
            "name": "Coin Bag",
            "is_container": True,
            "coins_min_cp": 500,
            "coins_max_cp": 5000,
            "coins_round_cp": 25,
            "value_cp": 50,
        },
    )
    client = login(club_admin)
    resp = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = resp.content.decode()
    assert "Coin range in this proposal: 5 gp to 50 gp, rounded to 2 sp 5 cp" in content


def test_item_update_preview_changes_range(club_admin, club, login, gm_connection):
    """Item update that changes the range shows the new range (live item path)."""
    bag = Item.objects.create(
        club=club,
        name="Bag",
        is_container=False,
        value_cp=100,
    )
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={
            "name": "Bag",
            "coins_min_cp": 100,
            "coins_max_cp": 1000,
            "coins_round_cp": 10,
        },
        before={"item_id": bag.pk},
        status="pending",
    )
    client = login(club_admin)
    resp = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = resp.content.decode()
    assert "Coin range in this proposal: 1 gp to 10 gp, rounded to 1 sp" in content


def test_item_update_preview_clears_range(club_admin, club, login, gm_connection):
    """Item update that clears the range says it will be removed."""
    bag = Item.objects.create(
        club=club,
        name="Bag",
        is_container=True,
        coins_min_cp=500,
        coins_max_cp=5000,
        coins_round_cp=25,
        value_cp=100,
    )
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={
            "name": "Bag",
            "coins_min_cp": "",
            "coins_max_cp": "",
            "coins_round_cp": "",
        },
        before={"item_id": bag.pk},
        status="pending",
    )
    client = login(club_admin)
    resp = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = resp.content.decode()
    assert "Coin range will be removed" in content


def test_decided_update_before_snapshot_no_coin_keys(club_admin, club, login, gm_connection):
    """Decided update from a before snapshot with no coin keys shows no coin line."""
    change = _make_change(
        club,
        gm_connection,
        "item_update",
        {"name": "Bag", "symbol": "XX"},
        before={"fields": {"name": "Bag", "symbol": "YY"}},
        status="approved",
    )
    client = login(club_admin)
    resp = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = resp.content.decode()
    assert "Coin range" not in content


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------


def test_summary_coins_max_cp(gm_connection, club):
    """change_summary shows 'largest amount -> 5 gp' for coins_max_cp."""
    conn, _ = gm_connection
    change = _make_change(club, gm_connection, "item_update", {"name": "Bag", "coins_max_cp": 500})
    assert change_summary(change) == "Bag: largest amount → 5 gp"


def test_summary_no_coin_keys_still_passes(gm_connection, club):
    """An item update without coin keys still summarises as before."""
    conn, _ = gm_connection
    change = _make_change(club, gm_connection, "item_update", {"name": "Bag", "symbol": "XX"})
    assert change_summary(change) == "Bag: symbol → XX"


# ---------------------------------------------------------------------------
# Field help
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "key, expected_label, expected_help",
    [
        (
            "coins_min_cp",
            "Smallest amount (copper)",
            "Copper pieces. 5 gp is 500, 1 pp is 1,000. Leave blank to remove the coin range.",
        ),
        (
            "coins_max_cp",
            "Largest amount (copper)",
            "Copper pieces. 5 gp is 500, 1 pp is 1,000. Leave blank to remove the coin range.",
        ),
        (
            "coins_round_cp",
            "Round to (copper)",
            "Copper pieces. 5 gp is 500, 1 pp is 1,000. Leave blank to remove the "
            "coin range. Optional. The roll lands on a multiple of this step, for "
            "example 25.",
        ),
    ],
)
def test_field_help_coin_keys(key, expected_label, expected_help):
    """Coin keys carry copper labels and unit-aware help."""
    assert field_label(key) == expected_label
    assert field_help(key) == expected_help
    assert field_unit(key) == "cp"


def test_field_help_units_stated_as_copper():
    """Every coin key states its unit as copper in FIELD_HELP and UNITS."""
    for key in ("coins_min_cp", "coins_max_cp", "coins_round_cp"):
        assert FIELD_HELP[key][2] == "cp"
        assert UNITS[key] == "cp"


# ---------------------------------------------------------------------------
# Demo data
# ---------------------------------------------------------------------------


def test_demo_seed_coin_bag_idempotent(game_master, club):
    """Running the seed twice leaves one coin bag proposal whose payload has the keys."""
    from accounts.models import Membership
    from agent_access.demo import seed
    from player_characters.models import Character as PC
    from shops.models import Shop

    owner = Membership.objects.get(user__email="gm@example.com", club=club)
    PC.objects.create(club=club, owner=owner, name="Aria Windrunner")
    PC.objects.create(club=club, owner=owner, name="Borin Stonefist")
    Item.objects.create(club=club, name="Wolf pelt", value_cp=200)
    Item.objects.create(club=club, name="Healing potion", value_cp=5000)
    Item.objects.create(club=club, name="Torch", value_cp=1)
    Shop.objects.create(club=club, name="The Rusty Lantern")

    seed(club)
    seed(club)

    pouches = ProposedChange.objects.filter(
        club=club, kind="item_create", payload__name="Pouch of Coins"
    )
    assert pouches.count() == 1
    payload = pouches.first().payload
    assert payload["coins_min_cp"] == 500
    assert payload["coins_max_cp"] == 5000
    assert payload["coins_round_cp"] == 25

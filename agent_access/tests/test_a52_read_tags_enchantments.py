"""A52: agents read item tags and enchantments."""

import pytest

from accounts.models import Membership
from agent_access.mcp.server import AgentContext
from agent_access.mcp.tools_enchantments_read import list_enchantments, list_item_tags
from agent_access.mcp.tools_lookup import get_item, search_items
from agent_access.tokens import create_token
from items.models import Item, ItemTag
from items.tests.factories import make_enchantment

pytestmark = [pytest.mark.story("A52"), pytest.mark.django_db]


@pytest.fixture
def gm_ctx(gm_connection):
    conn, _ = gm_connection
    return AgentContext(connection=conn, user=conn.user, club=conn.club)


@pytest.fixture
def player_ctx(club, other_player):
    member = Membership.objects.get(user=other_player, club=club)
    member.is_game_master = False
    member.is_club_admin = False
    member.save()
    conn = create_token(other_player, club, "Player agent")
    return AgentContext(connection=conn, user=other_player, club=club)


def _tag(club, name, retired=False):
    return ItemTag.objects.create(club=club, name=name, retired=retired)


def test_list_item_tags(gm_ctx, club, other_club):
    weapon = _tag(club, "weapon")
    _tag(club, "armor")
    _tag(club, "old", retired=True)
    _tag(other_club, "foreign")
    live = Item.objects.create(club=club, name="Sword", value_cp=1)
    gone = Item.objects.create(club=club, name="Gone", value_cp=1, retired=True)
    live.tags.add(weapon)
    gone.tags.add(weapon)

    out = list_item_tags(gm_ctx)
    assert [t["name"] for t in out["tags"]] == ["armor", "weapon"]
    assert {t["name"]: t["item_count"] for t in out["tags"]} == {"armor": 0, "weapon": 1}

    out = list_item_tags(gm_ctx, include_retired=True)
    names = {t["name"]: t["retired"] for t in out["tags"]}
    assert names == {"armor": False, "old": True, "weapon": False}

    page = list_item_tags(gm_ctx, limit=1)
    assert page["has_more"] is True and page["total"] == 2


def test_list_enchantments_gm_and_player(gm_ctx, player_ctx, club, other_club):
    tag = _tag(club, "weapon")
    ench = make_enchantment(
        club, flat_cp=1000, gm_details="secret", tags_added=[tag], require_all=[tag]
    )
    make_enchantment(club, name_pattern="{base} of Old", retired=True)
    make_enchantment(other_club, name_pattern="{base} foreign")

    out = list_enchantments(gm_ctx)
    assert out["total"] == 1
    row = out["enchantments"][0]
    assert row["id"] == ench.pk and row["retired"] is False
    assert row["gm_details"] == "secret"
    assert row["tags_added"] == ["weapon"] and row["require_all"] == ["weapon"]
    assert row["flat_cp"] == 1000 and row["flat_formatted"]
    from agent_access.change_kinds.enchantment import ENCHANTMENT_FIELDS

    assert set(ENCHANTMENT_FIELDS) <= set(row)

    assert "gm_details" not in list_enchantments(player_ctx)["enchantments"][0]

    out = list_enchantments(gm_ctx, include_retired=True)
    assert {r["name_pattern"] for r in out["enchantments"]} == {"{base} +1", "{base} of Old"}
    assert list_enchantments(gm_ctx, search="old", include_retired=True)["total"] == 1
    assert list_enchantments(gm_ctx, search="nomatch")["total"] == 0


def test_get_item_plain_and_generated(gm_ctx, club):
    sword = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    sword.tags.add(_tag(club, "weapon"), _tag(club, "armor"))
    ench = make_enchantment(club)
    gen = Item.objects.create(
        club=club,
        name="Longsword +1",
        value_cp=1500,
        base_item=sword,
        enchantment=ench,
        enchantment_choice="fire",
    )

    plain = get_item(gm_ctx, sword.pk)
    assert plain["tags"] == ["armor", "weapon"]
    assert plain["base_item_id"] is None and plain["enchantment_id"] is None
    assert plain["enchantment"] is None and plain["enchantment_choice"] is None

    data = get_item(gm_ctx, gen.pk)
    assert data["base_item_id"] == sword.pk
    assert data["enchantment_id"] == ench.pk
    assert data["enchantment"] == "{base} +1"
    assert data["enchantment_choice"] == "fire"
    assert data["tags"] == []


def test_search_items_rows(gm_ctx, club, django_assert_max_num_queries):
    tag = _tag(club, "weapon")
    sword = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    sword.tags.add(tag)
    ench = make_enchantment(club)
    Item.objects.create(
        club=club, name="Longsword +1", value_cp=1500, base_item=sword, enchantment=ench
    )
    for i in range(5):
        Item.objects.create(club=club, name=f"Extra {i}", value_cp=1).tags.add(tag)

    out = search_items(gm_ctx, query="Longsword")
    rows = {r["name"]: r for r in out["items"]}
    assert rows["Longsword"]["tags"] == ["weapon"]
    assert rows["Longsword"]["enchantment_id"] is None
    gen = rows["Longsword +1"]
    assert gen["base_item_id"] == sword.pk and gen["base_item_name"] == "Longsword"
    assert gen["enchantment_id"] == ench.pk and gen["enchantment"] == "{base} +1"
    assert gen["enchantment_choice"] is None and gen["tags"] == []

    compact = search_items(gm_ctx, query="Longsword", compact=True)["items"][0]
    assert "tags" not in compact and "enchantment_id" not in compact

    with django_assert_max_num_queries(25):
        search_items(gm_ctx, limit=100)


def test_tools_over_endpoint(call, describe_via_mcp, gm_connection, club):
    _, secret = gm_connection
    _tag(club, "weapon")
    make_enchantment(club)
    err, res = call(secret, "list_item_tags")
    assert not err
    err, res = call(secret, "list_enchantments")
    assert not err
    err, data = describe_via_mcp(secret, topic="items")
    assert not err
    assert "list_item_tags" in {t["name"] for t in data["tools"]}
    err, data = describe_via_mcp(secret, topic="enchantments")
    assert not err
    assert "list_enchantments" in {t["name"] for t in data["tools"]}

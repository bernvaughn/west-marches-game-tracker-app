"""Tests for generated items in MCP tools (search_items, get_item) (U212)."""

import pytest

from agent_access.mcp.server import AgentContext
from agent_access.tokens import create_token
from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def player_ctx(club, other_player):
    """A non-GM member AgentContext (bypasses bearer auth)."""
    from accounts.models import Membership

    member = Membership.objects.get(user=other_player, club=club)
    member.is_game_master = False
    member.is_club_admin = False
    member.save()
    conn = create_token(other_player, club, "Player agent")
    return AgentContext(connection=conn, user=other_player, club=club)


@pytest.fixture
def gm_ctx(gm_connection):
    conn, _ = gm_connection
    return AgentContext(connection=conn, user=conn.user, club=conn.club)


def test_mcp_search_items_finds_generated_item_by_name(gm_ctx, club):
    """search_items finds generated item by name."""
    from agent_access.mcp.tools_lookup import search_items

    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    result = search_items(gm_ctx, query=gen.name)
    assert result["total"] >= 1
    found = any(item["id"] == gen.pk for item in result["items"])
    assert found


def test_mcp_search_items_finds_generated_item_by_merged_traits(gm_ctx, club):
    """search_items finds generated item by merged traits."""
    from agent_access.mcp.tools_lookup import search_items

    base = Item.objects.create(club=club, name="Armor", value_cp=1000, traits="Heavy")
    enchantment = make_enchantment(club, traits="Magical")
    gen = make_generated_item(base, enchantment)

    result = search_items(gm_ctx, query="Magical")
    assert result["total"] >= 1
    found = any(item["id"] == gen.pk for item in result["items"])
    assert found


def test_mcp_search_items_compact_includes_generated(gm_ctx, club):
    """search_items compact mode includes generated items."""
    from agent_access.mcp.tools_lookup import search_items

    base = Item.objects.create(club=club, name="Sword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    result = search_items(gm_ctx, query="Sword", compact=True)
    assert result["total"] >= 1
    found = any(item["id"] == gen.pk for item in result["items"])
    assert found
    if found:
        item = next(i for i in result["items"] if i["id"] == gen.pk)
        assert "id" in item
        assert "name" in item
        assert "value_cp" in item
        assert "value" in item
        assert "rarity" in item
        assert "weight" in item


def test_mcp_get_item_returns_generated_item(gm_ctx, club):
    """get_item returns generated item with new fields."""
    from agent_access.mcp.tools_lookup import get_item

    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1", flat_cp=100)
    gen = make_generated_item(base, enchantment)

    result = get_item(gm_ctx, gen.pk)
    assert result["id"] == gen.pk
    assert result["name"] == gen.name
    # New fields for generated items
    assert result["base_item_id"] == base.pk
    assert result["base_item_name"] == base.name
    assert result["enchantment"] == enchantment.name_pattern
    assert result["enchantment_choice"] is None


def test_mcp_get_item_generated_with_choice(gm_ctx, club):
    """get_item returns generated item with choice."""
    from agent_access.mcp.tools_lookup import get_item

    base = Item.objects.create(club=club, name="Armor", value_cp=1000)
    enchantment = make_enchantment(
        club,
        name_pattern="{base} of Resistance",
        choice_label="Resistance type",
        choices=["Fire", "Cold"],
    )
    gen = make_generated_item(base, enchantment, choice="Fire")

    result = get_item(gm_ctx, gen.pk)
    assert result["id"] == gen.pk
    assert result["base_item_id"] == base.pk
    assert result["base_item_name"] == base.name
    assert result["enchantment"] == enchantment.name_pattern
    assert result["enchantment_choice"] == "Fire"


def test_mcp_get_item_plain_item_has_null_fields(gm_ctx, club):
    """get_item returns null for generated fields on plain items."""
    from agent_access.mcp.tools_lookup import get_item

    item = Item.objects.create(club=club, name="Rope", value_cp=100)

    result = get_item(gm_ctx, item.pk)
    assert result["id"] == item.pk
    assert result["base_item_id"] is None
    assert result["base_item_name"] is None
    assert result["enchantment"] is None
    assert result["enchantment_choice"] is None


def test_mcp_get_item_hides_gm_details_for_non_gm(gm_ctx, player_ctx, club):
    """get_item hides gm_details from non-GM for generated items."""
    from agent_access.mcp.tools_lookup import get_item

    base = Item.objects.create(club=club, name="Sword", value_cp=100, gm_details="Base secret")
    enchantment = make_enchantment(club, gm_details="Enchant secret")
    gen = make_generated_item(base, enchantment)

    result = get_item(player_ctx, gen.pk)
    assert "gm_details" not in result


def test_mcp_get_item_shows_gm_details_for_gm(gm_ctx, club):
    """get_item shows gm_details for GM for generated items."""
    from agent_access.mcp.tools_lookup import get_item

    base = Item.objects.create(club=club, name="Sword", value_cp=100, gm_details="Base secret")
    enchantment = make_enchantment(club, gm_details="Enchant secret")
    gen = make_generated_item(base, enchantment)

    result = get_item(gm_ctx, gen.pk)
    assert "gm_details" in result
    assert "Base secret" in result["gm_details"]
    assert "Enchant secret" in result["gm_details"]


def test_mcp_other_club_generated_item_not_found(gm_ctx, club, other_club):
    """get_item and search_items don't find generated items from other clubs."""
    from agent_access.mcp.tools_lookup import get_item, search_items

    base = Item.objects.create(club=other_club, name="Other Sword", value_cp=100)
    enchantment = make_enchantment(other_club)
    gen = make_generated_item(base, enchantment)

    # search_items
    result = search_items(gm_ctx, query="Other Sword")
    found = any(item["id"] == gen.pk for item in result["items"])
    assert not found

    # get_item
    with pytest.raises(Exception, match="No item with id"):
        get_item(gm_ctx, gen.pk)

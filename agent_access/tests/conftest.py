import json

import pytest

from accounts.models import Club, Membership, User
from agent_access.models import ProposedChange
from agent_access.tokens import create_token
from character_options.models import Background, CharacterClass
from character_options.services import seed_default_options
from items.models import Item
from starting_equipment.models import StartingEquipmentTemplate


@pytest.fixture
def gm_client(login, game_master):
    return login(game_master)


@pytest.fixture
def se_connection(se_club):
    """Agent connection for starting equipment tests."""
    user = User.objects.create_user("se_gm@example.com", password="pw", display_name="SE GM")
    Membership.objects.create(user=user, club=se_club, is_game_master=True)
    connection, _ = create_token(user, se_club, "SE Agent")
    return connection


@pytest.fixture
def other_club_gm_connection(other_club):
    user = User.objects.create_user("gm2@example.com", password="pw", display_name="GM Two")
    Membership.objects.create(user=user, club=other_club, is_game_master=True)
    return create_token(user, other_club, "Other agent")


@pytest.fixture
def se_other_club_gm_connection(se_other_club):
    user = User.objects.create_user("se_gm2@example.com", password="pw", display_name="SE GM Two")
    Membership.objects.create(user=user, club=se_other_club, is_game_master=True)
    return create_token(user, se_other_club, "SE Other agent")


H = {"HTTP_HOST": "testserver"}


@pytest.fixture
def call(mcp_raw):
    """Shared fixture to call MCP tools via mcp_raw with testserver host."""

    def _call(secret, tool, /, **arguments):
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
        result = mcp_raw(secret, body, headers=H).json()["result"]
        return result.get("isError", False), result

    return _call


@pytest.fixture
def make_change():
    """Factory for creating ProposedChange instances.

    Usage: make_change(connection=conn, kind='shop_create', payload={}, status='pending', **kw)
    """

    def _make(connection=None, kind="shop_create", payload=None, status="pending", **kw):
        if payload is None:
            payload = {
                "name": "Test Shop",
                "description": "",
                "keeper_name": "",
                "keeper_description": "",
                "color": "parchment",
                "silhouette": "hooded_trader",
                "building": "general_store",
                "street_position": 0,
                "symbol": "",
                "sell_percent": 100,
                "buy_percent": 50,
            }
        if connection is None:
            # Will be overridden in tests that need a real connection
            from agent_access.models import AgentConnection

            connection = AgentConnection.objects.first()
        club = connection.club if connection else None
        return ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind=kind,
            payload=payload,
            status=status,
            **kw,
        )

    return _make


# --- Starting equipment test fixtures ---


@pytest.fixture
def se_club(db):
    """Club with default options seeded for starting_equipment tests."""
    club = Club.objects.create(name="SE Club", slug="se-club")
    seed_default_options(club)
    return club


@pytest.fixture
def se_other_club(db):
    """Second club with default options seeded."""
    club = Club.objects.create(name="SE Club B", slug="se-club-b")
    seed_default_options(club)
    return club


@pytest.fixture
def se_active_template(se_club):
    """Active starting equipment template."""
    return StartingEquipmentTemplate.objects.create(
        club=se_club, name="Active Template", is_active=True, description="Active template"
    )


@pytest.fixture
def se_inactive_template(se_club):
    """Inactive starting equipment template."""
    return StartingEquipmentTemplate.objects.create(
        club=se_club, name="Inactive Template", is_active=False
    )


@pytest.fixture
def se_class_fighter(se_club):
    """CharacterClass Fighter (seeded by club fixture)."""
    return CharacterClass.objects.get(club=se_club, name="Fighter")


@pytest.fixture
def se_class_wizard(se_club):
    """CharacterClass Wizard (seeded by club fixture)."""
    return CharacterClass.objects.get(club=se_club, name="Wizard")


@pytest.fixture
def se_bg_acolyte(se_club):
    """Background Acolyte (seeded by club fixture)."""
    return Background.objects.get(club=se_club, name="Acolyte")


@pytest.fixture
def se_bg_sage(se_club):
    """Background Sage (seeded by club fixture)."""
    return Background.objects.get(club=se_club, name="Sage")


@pytest.fixture
def se_item_sword(se_club):
    """Item for class equipment."""
    return Item.objects.create(club=se_club, name="Longsword", value_cp=1500)


@pytest.fixture
def se_item_armor(se_club):
    """Second item for class equipment."""
    return Item.objects.create(club=se_club, name="Chain Mail", value_cp=7500)


@pytest.fixture
def se_item_retired(se_club):
    """Retired item."""
    return Item.objects.create(club=se_club, name="Old Sword", value_cp=100, retired=True)


@pytest.fixture
def se_coin_bag(se_club):
    """Coin bag item (container with coin range)."""
    return Item.objects.create(
        club=se_club,
        name="Coin Bag",
        value_cp=0,
        is_container=True,
        coins_min_cp=100,
        coins_max_cp=1000,
        coins_round_cp=10,
    )


@pytest.fixture
def describe_via_mcp(call):
    """Call describe_mcp over /mcp. Return (is_error, data); data is parsed text on success."""

    def _describe(secret, **arguments):
        is_error, result = call(secret, "describe_mcp", **arguments)
        if is_error:
            return is_error, result
        return is_error, json.loads(result["content"][0]["text"])

    return _describe

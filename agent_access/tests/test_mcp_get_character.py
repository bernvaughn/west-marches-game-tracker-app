"""Tests for the MCP get_character tool."""

import json
from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Membership, Message, User
from items.models import Item
from ledger.coins import format_coins
from ledger.models import LedgerEntry, LedgerLine
from ledger.services import record
from player_characters.models import Character

pytestmark = [pytest.mark.django_db]


def _today():
    return timezone.localdate()


@pytest.fixture
def character_with_ledger(club, character, item):
    """Create a character with ledger entries: coins, items, reversed entry, source_message."""
    character.armor_class = 15
    character.save()
    # Create a second item
    other_item = Item.objects.create(club=club, name="Potion", value_cp=50)
    # Award 5 gp (500 cp)
    record(character, "award", [LedgerLine(item=None, quantity=0, coins=500)])
    # Award 2 of item
    record(character, "award", [LedgerLine(item=item, quantity=2, coins=0)])
    # Award 1 of other_item
    record(character, "award", [LedgerLine(item=other_item, quantity=1, coins=0)])
    # Consume 1 of item
    record(character, "consumed", [LedgerLine(item=item, quantity=-1, coins=0)])
    # Adjustment with note and source_message (private message)
    other_user = User.objects.create_user(
        "sender@example.com", password="pw", display_name="Sender"
    )
    other_membership = Membership.objects.create(user=other_user, club=club, is_game_master=False)
    private_msg = Message.objects.create(
        club=club,
        sender=other_membership,
        body="Hidden note",
    )
    record(
        character,
        "adjustment",
        [LedgerLine(item=item, quantity=1, coins=0)],
        note="From private msg",
        source_message=private_msg,
    )
    # Reversal of the first award
    first_entry = LedgerEntry.objects.filter(character=character, kind="award").first()
    record(
        character,
        "reversal",
        [LedgerLine(item=None, quantity=0, coins=-500)],
        reverses=first_entry,
    )
    return character


def sc(mcp, secret, tool, **args):
    status, result = mcp(secret, tool, **args)
    assert status == 200 and not result.get("isError"), result
    return result["structuredContent"]


def test_get_character_happy_path(mcp, gm_connection, character_with_ledger, item):
    """Happy path: coins and item quantities match the ledger;
    coins_formatted matches format_coins."""
    secret = gm_connection[1]
    char = character_with_ledger

    data = sc(mcp, secret, "get_character", character_id=char.pk)

    # Basic fields
    assert data["id"] == char.pk
    assert data["name"] == char.name
    assert data["owner_display_name"] == char.owner.user.display_name
    assert data["status"] == "living"
    assert data["died_on"] is None
    assert data["level"] == char.level
    assert data["char_class"] == char.char_class
    assert data["species"] == char.species
    assert data["background"] == char.background

    # Coins: 500 (award) - 500 (reversal) = 0
    assert data["coins"] == 0
    assert data["coins_formatted"] == format_coins(0)

    # Items: 2 - 1 + 1 = 2 of Rope, 1 of Potion
    items = {i["item_name"]: i for i in data["items"]}
    assert "Rope" in items
    assert items["Rope"]["quantity"] == 2
    assert "Potion" in items
    assert items["Potion"]["quantity"] == 1

    # Sorted by name then id
    names = [i["item_name"] for i in data["items"]]
    assert names == sorted(names)


def test_get_character_reversed_and_negative_lines_net_out(
    mcp, gm_connection, character_with_ledger, item
):
    """Reversed or negative lines net out;
    zero-quantity items are not listed."""
    secret = gm_connection[1]
    char = character_with_ledger

    data = sc(mcp, secret, "get_character", character_id=char.pk)

    # The reversal should net out the first award (coins = 0)
    assert data["coins"] == 0
    assert data["coins_formatted"] == format_coins(0)

    # Item quantity is 2 (2 awarded - 1 consumed + 1 adjustment = 2)
    item_data = next(i for i in data["items"] if i["item_name"] == "Rope")
    assert item_data["quantity"] == 2

    # If an item had zero net quantity, it should not appear
    # Add another entry to bring item to zero
    record(char, "consumed", [LedgerLine(item=item, quantity=-2, coins=0)])
    data = sc(mcp, secret, "get_character", character_id=char.pk)
    items = {i["item_name"]: i for i in data["items"]}
    assert "Rope" not in items  # Zero quantity not listed


def test_get_character_history_paging(mcp, gm_connection, character_with_ledger):
    """History order newest first; limit/offset/has_more/history_total work; limit clamps."""
    secret = gm_connection[1]
    char = character_with_ledger

    # Default limit 20, should get all entries
    data = sc(mcp, secret, "get_character", character_id=char.pk)
    assert data["history_total"] == 6  # 5 entries + 1 reversal
    assert data["has_more"] is False
    assert data["offset"] == 0
    assert data["limit"] == 20

    # Check order: newest first (reversal is newest)
    history = data["history"]
    assert history[0]["kind"] == "reversal"
    kinds = [e["kind"] for e in history]
    assert kinds == ["reversal", "adjustment", "consumed", "award", "award", "award"]

    # Test paging with limit=2
    data = sc(mcp, secret, "get_character", character_id=char.pk, limit=2, offset=0)
    assert len(data["history"]) == 2
    assert data["has_more"] is True
    assert data["offset"] == 0
    assert data["limit"] == 2
    assert data["history_total"] == 6

    # Next page
    data = sc(mcp, secret, "get_character", character_id=char.pk, limit=2, offset=2)
    assert len(data["history"]) == 2
    assert data["offset"] == 2
    assert data["has_more"] is True

    # Past end
    data = sc(mcp, secret, "get_character", character_id=char.pk, limit=2, offset=100)
    assert data["history"] == []
    assert data["has_more"] is False
    assert data["offset"] == 100

    # Limit clamping
    data = sc(mcp, secret, "get_character", character_id=char.pk, limit=500)
    assert data["limit"] == 100  # MAX_LIMIT
    data = sc(mcp, secret, "get_character", character_id=char.pk, limit=0)
    assert data["limit"] == 1
    data = sc(mcp, secret, "get_character", character_id=char.pk, limit=-5)
    assert data["limit"] == 1


def test_get_character_cross_club(
    mcp, gm_connection, other_club_gm_connection, other_club, character
):
    """Cross-club id -> refusal with the 'No character' message.
    Same text as a missing id."""
    secret = gm_connection[1]

    # Create a character in the other club
    other_owner = Membership.objects.get(user=other_club_gm_connection[0].user, club=other_club)
    other_char = Character.objects.create(club=other_club, owner=other_owner, name="Other Char")

    # Try to access other club's character from this club's connection
    status, result = mcp(secret, "get_character", character_id=other_char.pk)
    assert status == 200
    assert result.get("isError") is True
    assert f"No character with id {other_char.pk} in this club." in result["content"][0]["text"]

    # Missing id gives same message
    status, result = mcp(secret, "get_character", character_id=99999)
    assert status == 200
    assert result.get("isError") is True
    assert "No character with id 99999 in this club." in result["content"][0]["text"]


def test_get_character_no_leaks(
    mcp, gm_connection, character_with_ledger, game_master, other_player
):
    """No leaks: owner email, Character.description,
    and source_message note are absent."""
    secret = gm_connection[1]
    char = character_with_ledger

    # Set a description on the character
    char.description = "SECRET DESCRIPTION"
    char.physical_description = "Blue cloak"
    char.height_in = 62
    char.weight_lb = 150
    char.save()

    data = sc(mcp, secret, "get_character", character_id=char.pk)

    # Full JSON dump
    dump = json.dumps(data)

    # Owner email not present
    assert game_master.email not in dump
    assert other_player.email not in dump

    # Character description not present
    assert "SECRET DESCRIPTION" not in dump
    assert data["physical_description"] == "Blue cloak"
    assert data["height_in"] == 62
    assert data["weight_lb"] == 150

    # Note on entry with source_message is blanked
    for entry in data["history"]:
        if entry["kind"] == "adjustment":
            assert entry["note"] == "", f"Note should be blanked for source_message entry: {entry}"
        else:
            # Other entries should have their note (or empty string)
            pass


def test_get_character_archived_and_dead(mcp, gm_connection, club):
    """Archived and dead characters resolve with the right status."""
    owner = Membership.objects.get(user=gm_connection[0].user, club=club)

    # Archived character
    archived = Character.objects.create(
        club=club, owner=owner, name="Archived Char", archived_at=timezone.now()
    )
    data = sc(mcp, gm_connection[1], "get_character", character_id=archived.pk)
    assert data["status"] == "archived"
    assert data["died_on"] is None

    # Dead character
    dead = Character.objects.create(
        club=club, owner=owner, name="Dead Char", died_on=_today() - timedelta(days=1)
    )
    data = sc(mcp, gm_connection[1], "get_character", character_id=dead.pk)
    assert data["status"] == "dead"
    assert data["died_on"] == (_today() - timedelta(days=1)).isoformat()

    # Archived and dead (archived takes precedence)
    both = Character.objects.create(
        club=club,
        owner=owner,
        name="Both Char",
        died_on=_today() - timedelta(days=1),
        archived_at=timezone.now(),
    )
    data = sc(mcp, gm_connection[1], "get_character", character_id=both.pk)
    assert data["status"] == "archived"
    assert data["died_on"] == (_today() - timedelta(days=1)).isoformat()


def test_get_character_read_only_annotation(mcp_raw, gm_connection):
    """tools/list shows get_character with readOnlyHint=true."""
    _, secret = gm_connection
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    response = mcp_raw(secret, body)
    assert response.status_code == 200
    tools = {t["name"]: t for t in response.json()["result"]["tools"]}
    assert "get_character" in tools
    assert tools["get_character"]["annotations"]["readOnlyHint"] is True
    assert tools["get_character"]["annotations"]["destructiveHint"] is False
    assert tools["get_character"]["annotations"]["openWorldHint"] is False


def test_get_character_describe_mcp_lists_read_only(gm_connection):
    """describe_mcp lists get_character with read_only true."""
    from agent_access.mcp.tools_describe import describe_mcp

    connection = gm_connection[0]

    class MockContext:
        def __init__(self, connection):
            self.connection = connection
            self.club = connection.club
            self.user = connection.user

    ctx = MockContext(connection)
    get_char_tool = describe_mcp(ctx, tool="get_character")["tool"]
    assert get_char_tool["read_only"] is True


def test_get_character_query_count_bounded(
    mcp, gm_connection, character_with_ledger, django_assert_max_num_queries
):
    """Query count is bounded so history does not run N+1 queries."""
    secret = gm_connection[1]
    char = character_with_ledger

    # Should use a small, bounded number of queries (prefetch handles lines)
    # Note: authentication adds ~5 queries; tool itself uses ~9 queries
    # 24 = 20 + 3 for worn_state (AC method, worn marks, held items); +1 for hit point rows
    #      + 1 for the latest ability roll (build.abilities).
    # +1 for the hit point rule, +1 for the viewer check, +1 for the subclass picks
    with django_assert_max_num_queries(28):
        sc(mcp, secret, "get_character", character_id=char.pk, limit=50)


def test_get_character_history_lines_detail(mcp, gm_connection, character_with_ledger, item):
    """History lines have item_id, item_name, quantity,
    coins, coins_formatted."""
    secret = gm_connection[1]
    char = character_with_ledger

    data = sc(mcp, secret, "get_character", character_id=char.pk)

    # Check each history entry has lines with the right structure
    for entry in data["history"]:
        assert "entry_id" in entry
        assert "date" in entry
        assert "kind" in entry
        assert "note" in entry
        assert "via_agent" in entry
        assert "reverses_entry_id" in entry
        assert "lines" in entry
        for line in entry["lines"]:
            assert "item_id" in line
            assert "item_name" in line
            assert "quantity" in line
            assert "coins" in line
            assert "coins_formatted" in line
            assert line["coins_formatted"] == format_coins(line["coins"])

    # Check reversal entry has reverses_entry_id
    reversal = next(e for e in data["history"] if e["kind"] == "reversal")
    assert reversal["reverses_entry_id"] is not None

    # Check award entries have coins
    awards = [e for e in data["history"] if e["kind"] == "award"]
    for award in awards:
        for line in award["lines"]:
            if line["coins"] != 0:
                assert line["coins"] == 500 or line["coins"] == -500
                assert line["item_id"] is None
                assert line["item_name"] is None

import json
from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Membership
from items.models import Item
from items.tests.factories import make_item_tag
from ledger.coins import format_coins
from player_characters.models import Character
from quests.models import Quest, QuestCompletion, QuestRequirement, QuestReward

pytestmark = [pytest.mark.story("A2"), pytest.mark.django_db]


@pytest.fixture
def world(club, other_club, character, item, other_player, gm_connection, other_club_gm_connection):
    owner = Membership.objects.get(user=other_player, club=club)
    Character.objects.filter(pk=character.pk).update(name="Aria")
    Character.objects.create(club=club, owner=owner, name="Bram", description="SECRET NOTE")
    Character.objects.create(club=club, owner=owner, name="aragorn")
    Item.objects.create(
        club=club, name="Healing Potion", description="restores hp", details="HIDDEN DETAIL"
    )
    magical = make_item_tag(club, "magical")
    Item.objects.create(club=club, name="Cloak").tags.add(magical)
    Item.objects.create(club=club, name="Old Sword", retired=True).tags.add(magical)
    other_owner = Membership.objects.get(user=other_club_gm_connection[0].user, club=other_club)
    Character.objects.create(club=other_club, owner=other_owner, name="Zed")
    Item.objects.create(club=other_club, name="Rope", description="other club")
    Item.objects.create(club=other_club, name="Foreign Magic").tags.add(
        make_item_tag(other_club, "magical")
    )
    return {"secret": gm_connection[1], "other": other_club_gm_connection[1]}


def sc(mcp, secret, tool, **args):
    status, result = mcp(secret, tool, **args)
    assert status == 200 and not result.get("isError")
    return result["structuredContent"]


def test_list_characters_all(mcp, world, character):
    rows = sc(mcp, world["secret"], "list_characters")["characters"]
    names = [r["name"] for r in rows]
    assert {"aragorn", "Aria", "Bram"} <= set(names)
    assert "Zed" not in names
    assert names == sorted(names, key=str.lower) or names == sorted(names)
    # Each row now has id, name, owner_display_name, status, died_on
    expected_fields = {
        "id",
        "name",
        "owner_display_name",
        "status",
        "died_on",
        "level",
        "class_summary",
    }
    assert all(set(r) == expected_fields for r in rows)
    assert rows[0]["owner_display_name"]


def test_list_characters_search(mcp, world):
    rows = sc(mcp, world["secret"], "list_characters", search="AR")["characters"]
    assert {r["name"] for r in rows} == {"Aria", "aragorn"}


def test_characters_cross_club(mcp, world):
    mine = sc(mcp, world["secret"], "list_characters")["characters"]
    assert "Zed" not in {r["name"] for r in mine}
    theirs = sc(mcp, world["other"], "list_characters")["characters"]
    assert [r["name"] for r in theirs] == ["Zed"]


def test_search_items_all(mcp, world, item):
    rows = sc(mcp, world["secret"], "search_items")["items"]
    names = {r["name"] for r in rows}
    assert "Old Sword" not in names and "Foreign Magic" not in names
    assert {"Healing Potion", "Cloak", item.name} <= names
    for r in rows:
        base_fields = {"id", "name", "description", "gm_details", "value_cp", "value"}
        # New fields: is_container (always), loot (for containers)
        assert base_fields.issubset(set(r))
        assert "is_container" in r
        assert r["value"] == format_coins(r["value_cp"])


def test_search_items_matches(mcp, world):
    s = world["secret"]
    assert [r["name"] for r in sc(mcp, s, "search_items", query="HP")["items"]] == [
        "Healing Potion"
    ]
    assert [r["name"] for r in sc(mcp, s, "search_items", query="MAGIC")["items"]] == ["Cloak"]
    assert [r["name"] for r in sc(mcp, s, "search_items", query="cloak")["items"]] == ["Cloak"]


def test_retired_never_listed(mcp, world):
    rows = sc(mcp, world["secret"], "search_items", query="Old Sword")["items"]
    assert rows == []


def test_limit_clamp(mcp, world, club):
    Item.objects.bulk_create([Item(club=club, name=f"Bulk {n}") for n in range(105)])
    s = world["secret"]
    assert len(sc(mcp, s, "search_items", limit=500)["items"]) == 100
    assert len(sc(mcp, s, "search_items", limit=0)["items"]) == 1
    assert len(sc(mcp, s, "search_items", limit=-5)["items"]) == 1
    assert len(sc(mcp, s, "search_items", limit=2)["items"]) == 2


def test_items_cross_club(mcp, world):
    mine = sc(mcp, world["secret"], "search_items", query="Rope")["items"]
    assert all(r["description"] != "other club" for r in mine)
    theirs = sc(mcp, world["other"], "search_items")["items"]
    assert {r["name"] for r in theirs} == {"Rope", "Foreign Magic"}
    assert not ({r["id"] for r in mine} & {r["id"] for r in theirs})


def test_no_leaks(mcp, world, game_master, other_player):
    s = world["secret"]
    dump = json.dumps(
        [
            sc(mcp, s, "list_characters"),
            sc(mcp, s, "search_items"),
        ]
    )
    assert game_master.email not in dump and other_player.email not in dump
    assert "SECRET NOTE" not in dump and "HIDDEN DETAIL" not in dump


def test_tools_listed(mcp_raw, world):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    tools = {t["name"]: t for t in mcp_raw(world["secret"], body).json()["result"]["tools"]}
    for name in ("list_characters", "search_items", "list_quests", "get_quest"):
        assert tools[name]["description"]


def _today():
    return timezone.localdate()


@pytest.fixture
def quests(club, item, other_club):
    reward = Item.objects.create(club=club, name="Healing potion", value_cp=5000)
    live = Quest.objects.create(
        club=club,
        name="Pelts for the Tanner",
        description="Bring winter pelts to the tanner.",
        start_date=_today() - timedelta(days=7),
    )
    QuestRequirement.objects.create(quest=live, item=item, quantity=2)
    QuestReward.objects.create(quest=live, coins=1000)
    QuestReward.objects.create(quest=live, item=reward, quantity=1)
    upcoming = Quest.objects.create(
        club=club,
        name="Raid the outpost",
        description="Scout first.",
        start_date=_today() + timedelta(days=1),
    )
    QuestRequirement.objects.create(quest=upcoming, item=item, quantity=1)
    QuestReward.objects.create(quest=upcoming, coins=500)
    ended = Quest.objects.create(
        club=club,
        name="Old quest",
        description="Finished long ago.",
        start_date=_today() - timedelta(days=10),
        end_date=_today() - timedelta(days=1),
    )
    QuestRequirement.objects.create(quest=ended, item=item, quantity=3)
    QuestReward.objects.create(quest=ended, coins=100)
    other_item = Item.objects.create(club=other_club, name="Other rope", value_cp=10)
    other = Quest.objects.create(
        club=other_club,
        name="Other club quest",
        description="Foreign.",
        start_date=_today() - timedelta(days=7),
    )
    QuestRequirement.objects.create(quest=other, item=other_item, quantity=1)
    QuestReward.objects.create(quest=other, coins=999)
    return {"live": live, "upcoming": upcoming, "ended": ended, "other": other}


def qc(mcp, secret, tool, **args):
    """Call a tool and return (is_error, result)."""
    status, result = mcp(secret, tool, **args)
    assert status == 200
    return result.get("isError", False), result


def test_list_quests_all(mcp, world, quests):
    err, result = qc(mcp, world["secret"], "list_quests", status="all")
    assert not err
    rows = result["structuredContent"]["quests"]
    names = [r["name"] for r in rows]
    assert {"Pelts for the Tanner", "Raid the outpost", "Old quest"} <= set(names)
    assert "Other club quest" not in names
    assert result["structuredContent"]["limit"] == 25
    expected_fields = {
        "id",
        "name",
        "description",
        "start_date",
        "end_date",
        "status",
        "max_completions",
        "max_per_character",
        "completions_count",
    }
    assert all(set(r) == expected_fields for r in rows)
    assert result["structuredContent"]["limit"] == 25


def test_list_quests_search(mcp, world, quests):
    rows = sc(mcp, world["secret"], "list_quests", search="pelts")["quests"]
    assert [r["name"] for r in rows] == ["Pelts for the Tanner"]
    rows = sc(mcp, world["secret"], "list_quests", search="TANNER")["quests"]
    assert [r["name"] for r in rows] == ["Pelts for the Tanner"]


def test_list_quests_status_filter(mcp, world, quests):
    live = sc(mcp, world["secret"], "list_quests", status="live")["quests"]
    assert [r["name"] for r in live] == ["Pelts for the Tanner"]
    upcoming = sc(mcp, world["secret"], "list_quests", status="upcoming")["quests"]
    assert [r["name"] for r in upcoming] == ["Raid the outpost"]
    ended = sc(mcp, world["secret"], "list_quests", status="ended")["quests"]
    assert [r["name"] for r in ended] == ["Old quest"]
    all_q = sc(mcp, world["secret"], "list_quests", status="all")["quests"]
    assert {r["name"] for r in all_q} == {"Pelts for the Tanner", "Raid the outpost", "Old quest"}


def test_list_quests_invalid_status(mcp, world):
    err, result = qc(mcp, world["secret"], "list_quests", status="weird")
    assert err
    text = result["content"][0]["text"]
    assert "live" in text and "upcoming" in text and "ended" in text and "all" in text


def test_list_quests_limit(mcp, world, club):
    Quest.objects.bulk_create([Quest(club=club, name=f"Bulk {n}") for n in range(30)])
    rows = sc(mcp, world["secret"], "list_quests", limit=10)["quests"]
    assert len(rows) == 10
    rows = sc(mcp, world["secret"], "list_quests", limit=0)["quests"]
    assert len(rows) == 1
    rows = sc(mcp, world["secret"], "list_quests", limit=-5)["quests"]
    assert len(rows) == 1


def test_list_quests_cross_club(mcp, world, quests):
    mine = sc(mcp, world["secret"], "list_quests")["quests"]
    assert "Other club quest" not in {r["name"] for r in mine}
    theirs = sc(mcp, world["other"], "list_quests")["quests"]
    assert [r["name"] for r in theirs] == ["Other club quest"]
    assert not ({r["id"] for r in mine} & {r["id"] for r in theirs})


def test_get_quest(mcp, world, quests, item):
    err, result = qc(mcp, world["secret"], "get_quest", quest_id=quests["live"].pk)
    assert not err
    data = result["structuredContent"]
    assert data["id"] == quests["live"].pk
    assert data["name"] == "Pelts for the Tanner"
    assert data["description"] == "Bring winter pelts to the tanner."
    assert data["status"] == "live"
    assert data["requirements"] == [{"item_id": item.pk, "item_name": "Rope", "quantity": 2}]
    rewards = {(r["item_name"], r["quantity"], r["coins"]) for r in data["rewards"]}
    assert rewards == {(None, 0, 1000), ("Healing potion", 1, 0)}
    assert data["completions_count"] == 0
    assert data["character_completions"] == {}


def test_get_quest_completions(mcp, world, quests, character):
    q = quests["live"]
    QuestCompletion.objects.create(quest=q, character=character, date=_today())
    QuestCompletion.objects.create(quest=q, character=character, date=_today())
    data = sc(mcp, world["secret"], "get_quest", quest_id=q.pk)
    assert data["completions_count"] == 2
    assert data["character_completions"] == {str(character.pk): 2}


def test_get_quest_unknown_id(mcp, world):
    err, result = qc(mcp, world["secret"], "get_quest", quest_id=99999)
    assert err
    assert "No quest with id 99999 in this club." in result["content"][0]["text"]


def test_get_quest_other_club(mcp, world, quests):
    err, result = qc(mcp, world["secret"], "get_quest", quest_id=quests["other"].pk)
    assert err
    assert "No quest with id" in result["content"][0]["text"]


def test_quests_no_leaks(mcp, world, quests, game_master, other_player):
    s = world["secret"]
    dump = json.dumps(
        [
            sc(mcp, s, "list_quests"),
            sc(mcp, s, "get_quest", quest_id=quests["live"].pk),
        ]
    )
    assert game_master.email not in dump and other_player.email not in dump

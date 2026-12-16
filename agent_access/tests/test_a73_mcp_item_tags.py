"""A73: MCP item tools read and propose tags, not traits."""

import pytest
from asgiref.sync import async_to_sync

from agent_access.mcp.limits import MAX_TAG_NAME
from agent_access.mcp.server import server
from agent_access.mcp.tools_describe import describe_mcp
from agent_access.models import ProposedChange
from agent_access.services.changes import approve
from items.models import Item, ItemTag
from items.tests.factories import make_item_tag

pytestmark = [pytest.mark.story("A73"), pytest.mark.django_db]


class _Ctx:
    def __init__(self, club):
        self.club = club


def _data(res):
    return res["structuredContent"]


def _tag_names(item):
    return sorted(item.tags.values_list("name", flat=True))


def test_propose_item_new_and_existing_tags(call, gm_connection, club, club_admin):
    make_item_tag(club, "blade")
    err, res = call(gm_connection[1], "propose_item", name="Sword", tags=["blade", "cursed"])
    assert not err
    assert not ItemTag.objects.filter(name="cursed").exists()
    change = ProposedChange.objects.get(pk=_data(res)["proposed_change_id"])
    assert change.status == "pending"
    approve(change, club_admin)
    assert _tag_names(Item.objects.get(name="Sword")) == ["blade", "cursed"]


def test_propose_item_update_new_tag_replaces(call, gm_connection, club, club_admin):
    rope = Item.objects.create(club=club, name="Rope")
    rope.tags.set([make_item_tag(club, "old")])
    err, res = call(gm_connection[1], "propose_item_update", name="Rope", tags=["fresh"])
    assert not err
    assert not ItemTag.objects.filter(name="fresh").exists()
    approve(ProposedChange.objects.get(pk=_data(res)["proposed_change_id"]), club_admin)
    assert _tag_names(rope) == ["fresh"]


def test_schemas_take_tags_not_traits():
    tools = {t.name: t for t in async_to_sync(server.list_tools)()}
    for name in ("propose_item", "propose_item_update"):
        props = tools[name].input_schema["properties"]
        assert "tags" in props
        assert "traits" not in props


def test_search_matches_tag_names_once(call, gm_connection, club):
    secret = gm_connection[1]
    ring = Item.objects.create(club=club, name="Ring")
    ring.tags.set([make_item_tag(club, "arcane"), make_item_tag(club, "arcane focus")])
    old = Item.objects.create(club=club, name="Wand")
    old.tags.set([make_item_tag(club, "arcane relic", retired=True)])
    Item.objects.create(club=club, name="Rope")
    err, res = call(secret, "search_items", query="arcane")
    assert not err
    data = _data(res)
    assert sorted(r["name"] for r in data["items"]) == ["Ring", "Wand"]
    assert data["total"] == 2
    for row in data["items"]:
        assert "tags" in row
        assert "traits" not in row


def test_get_item_returns_tags_not_traits(call, gm_connection, club):
    item = Item.objects.create(club=club, name="Ring")
    item.tags.set([make_item_tag(club, "arcane")])
    err, res = call(gm_connection[1], "get_item", item_id=item.pk)
    assert not err
    data = _data(res)
    assert data["tags"] == ["arcane"]
    assert "traits" not in data


def test_describe_lists_tag_limit(club):
    assert MAX_TAG_NAME == ItemTag._meta.get_field("name").max_length
    result = describe_mcp(_Ctx(club))
    assert result["limits"]["max_tag_name"] == MAX_TAG_NAME
    tools = {t["name"]: t for t in result["tools"]}
    fields = {f["name"]: f for f in tools["propose_item"]["fields"]}
    assert fields["tags"]["limit"] == {"key": "max_tag_name", "value": MAX_TAG_NAME}
    assert "traits" not in fields

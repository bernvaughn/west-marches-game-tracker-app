"""A53: tags on propose_item and propose_item_update."""

import pytest

from agent_access.change_kinds import ChangeNotUndoable
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, undo
from items.enchanting import get_or_create_generated_item
from items.models import Item, ItemTag
from items.tests.factories import make_enchantment, make_item_tag

pytestmark = [pytest.mark.story("A53"), pytest.mark.django_db]


@pytest.fixture
def tags(club):
    return make_item_tag(club, "Blade"), make_item_tag(club, "Magic")


@pytest.fixture
def rope(club):
    return Item.objects.create(club=club, name="Rope", value_cp=100)


def tag_names(item):
    return sorted(item.tags.values_list("name", flat=True))


def propose(call, secret, tool, **kw):
    err, res = call(secret, tool, **kw)
    return err, res["structuredContent"] if not err else res


def change_of(data):
    return ProposedChange.objects.get(pk=data["proposed_change_id"])


def test_create_with_mixed_case_tags(call, gm_connection, club, club_admin, tags):
    err, data = propose(
        call, gm_connection[1], "propose_item", name="Sword", tags=["bLADE", "MAGIC"]
    )
    assert not err
    change = approve(change_of(data), club_admin)
    assert tag_names(Item.objects.get(name="Sword")) == ["Blade", "Magic"]
    assert change.applied["tags"] == ["Blade", "Magic"]


def test_create_without_tags_leaves_none(call, gm_connection, club_admin, tags):
    err, data = propose(call, gm_connection[1], "propose_item", name="Plain")
    assert not err
    approve(change_of(data), club_admin)
    assert tag_names(Item.objects.get(name="Plain")) == []


def test_refusals_create_no_tag(call, gm_connection, club, other_club, tags):
    make_item_tag(other_club, "Foreign")
    make_item_tag(club, "Old", retired=True)
    count = ItemTag.objects.count()
    for bad in (["Nope"], ["Old"], ["Foreign"], ["Blade", "blade"]):
        err, _ = call(gm_connection[1], "propose_item", name="X", tags=bad)
        assert err
    err, res = call(gm_connection[1], "propose_item", name="X", tags=["Nope"])
    assert 'Unknown tag "Nope"' in str(res)
    assert ItemTag.objects.count() == count
    assert not ProposedChange.objects.exists()


def test_update_replaces_keeps_and_clears(call, gm_connection, club_admin, rope, tags):
    secret = gm_connection[1]
    rope.tags.set([tags[0]])
    err, data = propose(call, secret, "propose_item_update", name="Rope", tags=["magic"])
    assert not err
    approve(change_of(data), club_admin)
    assert tag_names(rope) == ["Magic"]

    err, data = propose(call, secret, "propose_item_update", name="Rope", description="Hemp")
    assert not err
    approve(change_of(data), club_admin)
    assert tag_names(rope) == ["Magic"]

    err, data = propose(call, secret, "propose_item_update", name="Rope", tags=[])
    assert not err
    approve(change_of(data), club_admin)
    assert tag_names(rope) == []


def test_generated_item_locked(call, gm_connection, club, tags):
    sword = Item.objects.create(club=club, name="Sword")
    generated = get_or_create_generated_item(sword, make_enchantment(club))
    err, res = call(gm_connection[1], "propose_item_update", name=generated.name, tags=["Blade"])
    assert err
    assert "enchant" in str(res).lower() or "generated" in str(res).lower()


def test_update_stale_when_tags_changed(call, gm_connection, club_admin, rope, tags):
    err, data = propose(call, gm_connection[1], "propose_item_update", name="Rope", tags=["Blade"])
    rope.tags.set([tags[1]])
    with pytest.raises(Exception, match="tags changed"):
        approve(change_of(data), club_admin)


def test_retired_after_proposal_refuses_update(call, gm_connection, club_admin, rope, tags):
    err, data = propose(call, gm_connection[1], "propose_item_update", name="Rope", tags=["Blade"])
    ItemTag.objects.filter(pk=tags[0].pk).update(retired=True)
    with pytest.raises(Exception, match='Tag "Blade" was retired'):
        approve(change_of(data), club_admin)
    assert tag_names(rope) == []


def test_retired_after_proposal_refuses_create(call, gm_connection, club_admin, tags):
    err, data = propose(call, gm_connection[1], "propose_item", name="Sword", tags=["Blade"])
    ItemTag.objects.filter(pk=tags[0].pk).update(retired=True)
    with pytest.raises(Exception, match='Tag "Blade" was retired'):
        approve(change_of(data), club_admin)
    assert not Item.objects.filter(name="Sword").exists()


def test_update_undo_restores_and_refuses(call, gm_connection, club_admin, rope, tags):
    secret = gm_connection[1]
    rope.tags.set([tags[0]])
    err, data = propose(call, secret, "propose_item_update", name="Rope", tags=["Magic"])
    change = approve(change_of(data), club_admin)
    rope.tags.set([tags[0], tags[1]])
    with pytest.raises(ChangeNotUndoable):
        undo(change, club_admin)
    rope.tags.set([tags[1]])
    undo(change, club_admin)
    assert tag_names(rope) == ["Blade"]


def test_create_undo_deletes_and_refuses(call, gm_connection, club_admin, tags):
    secret = gm_connection[1]
    err, data = propose(call, secret, "propose_item", name="Sword", tags=["Blade"])
    change = approve(change_of(data), club_admin)
    item = Item.objects.get(name="Sword")
    item.tags.add(tags[1])
    with pytest.raises(ChangeNotUndoable, match="tags"):
        undo(change, club_admin)
    item.tags.remove(tags[1])
    undo(change, club_admin)
    assert not Item.objects.filter(name="Sword").exists()
    assert ItemTag.objects.count() == 2


def test_diff_rows(call, gm_connection, rope, tags):
    from agent_access.change_kinds import get as get_kind

    rope.tags.set([tags[0]])
    err, data = propose(call, gm_connection[1], "propose_item_update", name="Rope", tags=["Magic"])
    change = change_of(data)
    row = next(r for r in get_kind("item_update").diff(change) if r.label == "Tags")
    assert (row.before, row.after) == ("Blade", "Magic")
    err, data = propose(
        call, gm_connection[1], "propose_item", name="Sword", tags=["Magic", "Blade"]
    )
    row = next(r for r in get_kind("item_create").diff(change_of(data)) if r.label == "Tags")
    assert (row.before, row.after) == ("—", "Blade, Magic")


def test_bundle_item_update_and_create_with_tags(gm_connection, club_admin, rope, tags):
    conn, _ = gm_connection
    rope.tags.set([tags[0]])
    children = [
        {
            "temp_id": "$u",
            "kind": "item_update",
            "payload": {"name": "Rope", "tags": ["magic"]},
        },
        {
            "temp_id": "$c",
            "kind": "item_create",
            "payload": {"name": "Lance", "tags": ["Blade"]},
        },
    ]
    change, _ = propose_bundle_svc(conn, children, name="Tags")
    assert tag_names(rope) == ["Blade"]
    change = approve(change, club_admin)
    assert tag_names(rope) == ["Magic"]
    assert tag_names(Item.objects.get(name="Lance")) == ["Blade"]
    undo(change, club_admin)
    assert tag_names(rope) == ["Blade"]
    assert not Item.objects.filter(name="Lance").exists()

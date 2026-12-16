"""A90: a bundle creates a new tag and its items and enchantments use it."""

import pytest

from agent_access.change_kinds import ChangeInvalid, ChangeNotApplicable
from agent_access.change_kinds.bundle import (
    approve_child,
    flat_to_children,
    update_bundle_children,
)
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, undo
from items.models import Enchantment, Item, ItemTag
from items.tests.factories import make_item_tag

pytestmark = [pytest.mark.story("A90"), pytest.mark.django_db]


@pytest.fixture
def rope(club):
    return Item.objects.create(club=club, name="Rope", value_cp=100, description="Hemp")


def flat(**extra):
    return {
        "new_tags": [{"name": "Shiny"}],
        "items": [{"temp_id": "$sword", "name": "Sword", "tags": ["shiny"]}],
        "item_updates": [{"name": "Rope", "tags": ["shiny"]}],
        **extra,
    }


def make(connection, **raw):
    parent, _ = propose_bundle_svc(connection, flat_to_children(raw))
    return parent


def test_one_approval_creates_the_tag_once_and_tags_both_items(
    club, club_admin, gm_connection, rope
):
    parent = make(gm_connection[0], **flat())
    kinds = {c.temp_id: c.kind for c in parent.children.all()}
    assert kinds["$tag1"] == "tag_create"
    assert not ItemTag.objects.filter(name="shiny").exists()
    approve(parent, club_admin)
    assert ItemTag.objects.filter(club=club, name="shiny").count() == 1
    assert sorted(Item.objects.get(name="Sword").tags.values_list("name", flat=True)) == ["shiny"]
    assert list(rope.tags.values_list("name", flat=True)) == ["shiny"]


def test_enchantment_can_require_the_new_tag(club, club_admin, gm_connection):
    raw = {
        "new_tags": [{"name": "glowy"}],
        "enchantments": [
            {"temp_id": "$ench", "name_pattern": "{base} +1", "require_any": ["glowy"]}
        ],
    }
    parent = make(gm_connection[0], **raw)
    approve(parent, club_admin)
    assert Enchantment.objects.filter(club=club).count() == 1
    assert ItemTag.objects.filter(club=club, name="glowy").count() == 1


def test_item_child_waits_for_the_tag_child(club, club_admin, gm_connection, rope):
    parent = make(gm_connection[0], **flat())
    with pytest.raises(ChangeNotApplicable) as exc:
        approve_child(parent.children.get(temp_id="$sword"), club_admin)
    assert "Waiting for: Create tag" in str(exc.value)
    approve_child(parent.children.get(temp_id="$tag1"), club_admin)
    approve_child(parent.children.get(temp_id="$sword"), club_admin)
    assert Item.objects.filter(name="Sword").exists()


def test_undo_removes_items_before_the_tag(club, club_admin, gm_connection, rope):
    parent = approve(make(gm_connection[0], **flat()), club_admin)
    undo(parent, club_admin)
    parent.refresh_from_db()
    assert parent.status == ProposedChange.Status.REVERSED
    assert not ItemTag.objects.filter(club=club, name="shiny").exists()
    assert not Item.objects.filter(name="Sword").exists()


def test_existing_tag_name_is_refused_with_the_temp_id(club, gm_connection):
    make_item_tag(club, "shiny")
    with pytest.raises(ChangeInvalid) as exc:
        make(gm_connection[0], new_tags=[{"name": "SHINY", "temp_id": "$dup"}])
    assert "$dup" in str(exc.value)


def test_game_master_connection_can_use_new_tags(club, gm_connection):
    parent = make(gm_connection[0], new_tags=[{"name": "plain"}])
    assert parent.children.get().kind == "tag_create"


def test_update_bundle_keeps_an_approved_tag_child(club, club_admin, gm_connection, rope):
    parent = make(gm_connection[0], **flat())
    approve_child(parent.children.get(temp_id="$tag1"), club_admin)
    raw = {"children": flat_to_children(flat())}
    result = update_bundle_children(gm_connection[0], parent, raw, None)
    assert not result.changed
    assert parent.children.get(temp_id="$tag1").status == ProposedChange.Status.APPROVED

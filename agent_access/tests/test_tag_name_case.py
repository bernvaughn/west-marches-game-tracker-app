"""U398: stored tag names are matched ignoring case (snapshots, previews, undo)."""

import pytest

from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from agent_access.previews import _example_bases
from agent_access.services.changes import approve, undo
from items.models import Item, ItemTag
from items.tests.factories import make_enchantment, make_item_tag

pytestmark = [pytest.mark.story("U398"), pytest.mark.django_db]


@pytest.fixture
def tag(club):
    return make_item_tag(club, "Weapon")


@pytest.fixture
def ench(club, tag):
    return make_enchantment(club, flat_cp=1000, require_all=[tag])


def lower(tag):
    ItemTag.objects.filter(pk=tag.pk).update(name=tag.name.lower())


def propose(club, kind, payload, connection):
    k = get_kind(kind)
    cleaned = k.validate(club, payload)
    return ProposedChange.objects.create(
        club=club,
        connection=connection,
        kind=kind,
        payload=cleaned,
        before=k.snapshot(club, cleaned),
        status="pending",
    )


def test_update_approves_after_tag_renamed_to_lower_case(
    gm_connection, club, club_admin, ench, tag
):
    change = propose(
        club, "enchantment_update", {"enchantment_id": ench.pk, "flat_cp": 5}, gm_connection[0]
    )
    lower(tag)
    approve(change, club_admin)
    ench.refresh_from_db()
    assert ench.flat_cp == 5


def test_retire_approves_after_tag_renamed_to_lower_case(
    gm_connection, club, club_admin, ench, tag
):
    change = propose(club, "enchantment_retire", {"enchantment_id": ench.pk}, gm_connection[0])
    lower(tag)
    approve(change, club_admin)
    ench.refresh_from_db()
    assert ench.retired


def test_update_undo_after_tag_renamed_to_lower_case(gm_connection, club, club_admin, ench, tag):
    change = propose(
        club, "enchantment_update", {"enchantment_id": ench.pk, "flat_cp": 5}, gm_connection[0]
    )
    approve(change, club_admin)
    change.refresh_from_db()
    lower(tag)
    undo(change, club_admin)
    ench.refresh_from_db()
    assert ench.flat_cp == 1000
    assert [t.name for t in ench.require_all.all()] == ["weapon"]


@pytest.mark.parametrize("field", ["require_all", "require_any"])
def test_preview_bases_match_tag_ignoring_case(club, tag, field):
    sword = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    sword.tags.add(tag)
    lower(tag)
    assert list(_example_bases(club, {field: ["Weapon"]})) == [sword]


def test_preview_bases_exclude_require_none_ignoring_case(club, tag):
    sword = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    sword.tags.add(tag)
    lower(tag)
    assert list(_example_bases(club, {"require_none": ["Weapon"]})) == []
    assert list(_example_bases(club, {"require_any": ["Nothing"]})) == []

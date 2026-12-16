"""U497: agent proposals match a tag name with underscores or spaces."""

import pytest

from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from agent_access.services.changes import approve
from items.models import ItemTag, normalize_tag_name, tag_named
from items.tests.factories import make_item_tag

pytestmark = [pytest.mark.story("U497"), pytest.mark.django_db]


def old_tag(club, name):
    """A tag stored with underscores, as before the rename."""
    tag = make_item_tag(club, "placeholder")
    ItemTag.objects.filter(pk=tag.pk).update(name=name)
    tag.refresh_from_db()
    return tag


def propose(club, connection, kind, payload):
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


def test_normalize_tag_name():
    assert normalize_tag_name("  Giant__Slayer ") == "giant slayer"


def test_tag_named_matches_either_form(club):
    tag = old_tag(club, "giant_slayer")
    qs = ItemTag.objects.filter(club=club)
    assert list(tag_named(qs, "giant slayer")) == [tag]
    assert list(tag_named(qs, "Giant_Slayer")) == [tag]
    assert not tag_named(qs, "giant").exists()


def test_item_create_reuses_underscore_tag(club, club_admin, gm_connection):
    tag = old_tag(club, "giant_slayer")
    change = propose(
        club, gm_connection[0], "item_create", {"name": "Sword", "tags": ["giant slayer"]}
    )
    approve(change, club_admin)
    assert list(ItemTag.objects.filter(club=club)) == [tag]


def test_item_create_new_tag_is_stored_with_spaces(club, club_admin, gm_connection):
    change = propose(
        club, gm_connection[0], "item_create", {"name": "Sword", "tags": ["Giant_Slayer"]}
    )
    approve(change, club_admin)
    assert list(ItemTag.objects.filter(club=club).values_list("name", flat=True)) == [
        "giant slayer"
    ]


def test_item_create_rejects_duplicate_across_forms(club, gm_connection):
    from agent_access.change_kinds import ChangeInvalid

    with pytest.raises(ChangeInvalid):
        get_kind("item_create").validate(
            club, {"name": "Sword", "tags": ["giant slayer", "giant_slayer"]}
        )


def test_enchantment_matches_underscore_tag(club):
    tag = old_tag(club, "giant_slayer")
    cleaned = get_kind("enchantment_create").validate(
        club, {"name_pattern": "{base} of X", "require_any": ["giant slayer"]}
    )
    assert cleaned["require_any"] == [tag.name]


def test_enchantment_matches_space_tag_with_underscore_name(club):
    make_item_tag(club, "giant slayer")
    cleaned = get_kind("enchantment_create").validate(
        club, {"name_pattern": "{base} of X", "require_any": ["giant_slayer"]}
    )
    assert cleaned["require_any"] == ["giant slayer"]

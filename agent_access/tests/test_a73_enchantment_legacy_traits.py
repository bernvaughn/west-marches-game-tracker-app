"""A73: enchantment proposals with a legacy ``traits`` key use tags and description."""

import pytest
from django.template.loader import render_to_string

from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.enchantment import enchantment_state
from agent_access.models import ProposedChange
from agent_access.previews import preview_for
from agent_access.services.changes import approve, undo
from items.models import Enchantment
from items.tests.factories import make_enchantment, make_item_tag

pytestmark = [pytest.mark.story("A73"), pytest.mark.django_db]


@pytest.fixture
def magic(club):
    return make_item_tag(club, "Magic")


def pending(club, connection, kind, payload, before=None):
    return ProposedChange.objects.create(
        club=club,
        connection=connection,
        kind=kind,
        payload=payload,
        before=before or {},
        status="pending",
    )


def legacy_before(ench, **extra):
    return {
        "enchantment_id": ench.pk,
        "state": {**enchantment_state(ench), "traits": ""},
        "generated_items": 0,
        "shop_lines": 0,
        **extra,
    }


def test_create_validate_converts_traits(club, magic):
    cleaned = get_kind("enchantment_create").validate(
        club,
        {
            "name_pattern": "{base} of Light",
            "traits": "Magic, Glows (dim light)",
            "description": "Shines.",
        },
    )
    assert "traits" not in cleaned
    assert cleaned["tags_added"] == ["Magic"]
    assert cleaned["description"] == "Shines.\n\nGlows\ndim light"


def test_create_applies_legacy_payload(club, club_admin, gm_connection, magic):
    change = pending(
        club,
        gm_connection[0],
        "enchantment_create",
        {"name_pattern": "{base} of Light", "traits": "Magic, Odd"},
    )
    approve(change, club_admin)
    ench = Enchantment.objects.get(club=club, name_pattern="{base} of Light")
    assert list(ench.tags_added.values_list("name", flat=True)) == ["Magic"]
    assert ench.description == "Odd"
    assert not make_item_tag_names(club) - {"Magic"}


def make_item_tag_names(club):
    from items.models import ItemTag

    return set(ItemTag.objects.filter(club=club).values_list("name", flat=True))


def test_legacy_update_adds_tag_and_text(club, club_admin, gm_connection, magic):
    ench = make_enchantment(club, description="Old.")
    change = pending(
        club,
        gm_connection[0],
        "enchantment_update",
        {"enchantment_id": ench.pk, "traits": "Magic, Odd"},
        legacy_before(ench),
    )
    approve(change, club_admin)
    ench.refresh_from_db()
    assert list(ench.tags_added.values_list("name", flat=True)) == ["Magic"]
    assert ench.description == "Old.\n\nOdd"


def test_empty_traits_on_update_changes_nothing(club, magic):
    ench = make_enchantment(club)
    cleaned = get_kind("enchantment_update").validate(
        club, {"enchantment_id": ench.pk, "traits": "", "flat_cp": 5}
    )
    assert cleaned == {"enchantment_id": ench.pk, "flat_cp": 5}


def test_stale_check_ignores_traits_in_snapshot(club, club_admin, gm_connection):
    ench = make_enchantment(club)
    change = pending(
        club,
        gm_connection[0],
        "enchantment_update",
        {"enchantment_id": ench.pk, "flat_cp": 7},
        legacy_before(ench),
    )
    approve(change, club_admin)
    ench.refresh_from_db()
    assert ench.flat_cp == 7
    other = make_enchantment(club, name_pattern="{base} +9")
    retire = pending(
        club,
        gm_connection[0],
        "enchantment_retire",
        {"enchantment_id": other.pk},
        legacy_before(other),
    )
    approve(retire, club_admin)
    other.refresh_from_db()
    assert other.retired


def test_undo_with_traits_in_snapshots(club, club_admin, gm_connection):
    ench = make_enchantment(club, flat_cp=1)
    change = pending(
        club,
        gm_connection[0],
        "enchantment_update",
        {"enchantment_id": ench.pk, "flat_cp": 7},
        legacy_before(ench),
    )
    approve(change, club_admin)
    change.refresh_from_db()
    change.applied["state"]["traits"] = ""
    change.save()
    undo(change, club_admin)
    ench.refresh_from_db()
    assert ench.flat_cp == 1


def test_undo_create_with_traits_in_snapshot(club, club_admin, gm_connection):
    change = pending(club, gm_connection[0], "enchantment_create", {"name_pattern": "{base} X"})
    approve(change, club_admin)
    change.refresh_from_db()
    change.applied["state"]["traits"] = ""
    change.save()
    undo(change, club_admin)
    assert not Enchantment.objects.filter(club=club, name_pattern="{base} X").exists()


def test_preview_and_diff_show_no_traits(club, gm_connection, magic):
    ench = make_enchantment(club)
    change = pending(
        club,
        gm_connection[0],
        "enchantment_update",
        {"enchantment_id": ench.pk, "traits": "Magic, Odd"},
        legacy_before(ench),
    )
    template, context = preview_for(change)
    assert "Magic" in context["state"]["tags_added"]
    assert "Odd" in context["state"]["description"]
    assert "traits" not in context["state"] or context["state"].get("traits") == ""
    html = render_to_string(template, {"preview": context})
    assert "Traits" not in html
    assert all(row.label != "Traits" for row in get_kind("enchantment_update").diff(change))

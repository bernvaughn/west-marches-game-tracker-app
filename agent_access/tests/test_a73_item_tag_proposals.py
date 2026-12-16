"""A73: item proposals carry tags, and legacy traits payloads still work."""

import pytest

from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.models import ProposedChange
from agent_access.previews import preview_for
from agent_access.services.changes import approve, edit, undo
from items.models import Item, ItemTag
from items.tests.factories import make_item_tag

pytestmark = [pytest.mark.story("A73"), pytest.mark.django_db]


@pytest.fixture
def rope(club):
    return Item.objects.create(club=club, name="Rope", value_cp=100, description="Hemp")


def tag_names(item):
    return sorted(item.tags.values_list("name", flat=True))


def propose_kind(club, connection, kind, payload):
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


def diff_row(change, label="Tags"):
    return next(r for r in get_kind(change.kind).diff(change) if r.label == label)


def test_create_mixes_new_and_existing_tags(club, club_admin, gm_connection):
    blade = make_item_tag(club, "blade")
    change = propose_kind(
        club, gm_connection[0], "item_create", {"name": "Sword", "tags": ["BLADE", " sharp "]}
    )
    assert change.payload["tags"] == ["blade", "sharp"]
    assert diff_row(change).after == "blade, sharp (new)"
    assert not ItemTag.objects.filter(name="sharp").exists()
    _, context = preview_for(change)
    assert context["proposed_tags"] == [
        {"name": "blade", "new": False, "color": blade.pill_color},
        {"name": "sharp", "new": True},
    ]
    approve(change, club_admin)
    assert tag_names(Item.objects.get(name="Sword")) == ["blade", "sharp"]


def test_update_replaces_tags_and_marks_new(club, club_admin, gm_connection, rope):
    rope.tags.set([make_item_tag(club, "old")])
    change = propose_kind(
        club, gm_connection[0], "item_update", {"name": "Rope", "tags": ["fresh"]}
    )
    row = diff_row(change)
    assert (row.before, row.after) == ("old", "fresh (new)")
    assert "Tags" in preview_for(change)[1]["changed"]
    approve(change, club_admin)
    assert tag_names(rope) == ["fresh"]


def test_retired_tag_refused_on_create_and_new_update(club, gm_connection, rope):
    make_item_tag(club, "gone", retired=True)
    with pytest.raises(ChangeInvalid):
        get_kind("item_create").validate(club, {"name": "X", "tags": ["gone"]})
    with pytest.raises(ChangeInvalid):
        get_kind("item_update").validate(club, {"name": "Rope", "tags": ["Gone"]})


def test_retired_tag_kept_when_item_has_it(club, club_admin, gm_connection, rope):
    rope.tags.set([make_item_tag(club, "gone", retired=True)])
    change = propose_kind(
        club, gm_connection[0], "item_update", {"name": "Rope", "tags": ["Gone", "extra"]}
    )
    approve(change, club_admin)
    assert tag_names(rope) == ["extra", "gone"]


def test_bundle_children_create_a_new_tag_once(club, club_admin, gm_connection):
    children = [
        {"temp_id": "$a", "kind": "item_create", "payload": {"name": "A", "tags": ["Shiny"]}},
        {"temp_id": "$b", "kind": "item_create", "payload": {"name": "B", "tags": ["shiny"]}},
    ]
    change, _ = propose_bundle_svc(gm_connection[0], children, name="Shiny")
    assert not ItemTag.objects.filter(name__iexact="shiny").exists()
    approve(change, club_admin)
    assert ItemTag.objects.filter(name__iexact="shiny").count() == 1
    assert tag_names(Item.objects.get(name="A")) == tag_names(Item.objects.get(name="B"))


LEGACY_CREATE = {"name": "Dart", "traits": "light, thrown (range 20/60)"}


def test_legacy_create_validate_converts(club, club_admin, gm_connection):
    change = propose_kind(club, gm_connection[0], "item_create", LEGACY_CREATE)
    assert "traits" not in change.payload
    assert change.payload["tags"] == ["light", "thrown"]
    assert change.payload["description"] == "range 20/60"
    approve(change, club_admin)
    item = Item.objects.get(name="Dart")
    assert tag_names(item) == ["light", "thrown"]
    assert item.description == "range 20/60"


def test_legacy_pending_create_payload_applies(club, club_admin, gm_connection, make_change):
    payload = {"name": "Dart", "description": "", "traits": "light, thrown (range 20/60)"}
    change = make_change(connection=gm_connection[0], kind="item_create", payload=payload)
    assert diff_row(change).after == "light (new), thrown (new)"
    approve(change, club_admin)
    item = Item.objects.get(name="Dart")
    assert tag_names(item) == ["light", "thrown"]
    assert item.description == "range 20/60"
    undo(change, club_admin)
    assert not Item.objects.filter(name="Dart").exists()


def test_legacy_pending_update_adds_and_never_removes(
    club, club_admin, gm_connection, rope, make_change
):
    rope.tags.set([make_item_tag(club, "keep")])
    fields = {"name": "Rope", "description": "Hemp", "traits": ""}
    change = make_change(
        connection=gm_connection[0],
        kind="item_update",
        payload={"name": "Rope", "traits": "light, thrown (range 20/60)"},
        before={
            "fields": fields,
            "slots": [],
            "tags": ["keep"],
            "item_id": rope.pk,
        },
    )
    row = diff_row(change)
    assert row.after == "keep, light (new), thrown (new)"
    approve(change, club_admin)
    rope.refresh_from_db()
    assert tag_names(rope) == ["keep", "light", "thrown"]
    assert rope.description == "Hemp\n\nrange 20/60"
    undo(change, club_admin)
    rope.refresh_from_db()
    assert tag_names(rope) == ["keep"]
    assert rope.description == "Hemp"


def test_legacy_stale_check_passes_for_converted_item(club, club_admin, gm_connection, make_change):
    # The item was converted by the migration: traits became tags, extras went to description.
    item = Item.objects.create(club=club, name="Spear", description="Long\n\nrange 20/60")
    item.tags.set([make_item_tag(club, "light"), make_item_tag(club, "thrown")])
    change = make_change(
        connection=gm_connection[0],
        kind="item_update",
        payload={"name": "Spear", "value_cp": 50},
        before={
            "fields": {
                "name": "Spear",
                "description": "Long",
                "traits": "light, thrown (range 20/60)",
                "value_cp": 0,
            },
            "slots": [],
            "item_id": item.pk,
        },
    )
    approve(change, club_admin)
    item.refresh_from_db()
    assert item.value_cp == 50


def test_legacy_review_edit_keeps_converted_tags(club, club_admin, gm_connection, make_change):
    payload = {"name": "Dart", "description": "", "traits": "light, thrown (range 20/60)"}
    change = make_change(connection=gm_connection[0], kind="item_create", payload=payload)
    edit(change, club_admin, {**payload, "description": "Small"})
    change.refresh_from_db()
    assert change.edited_payload["tags"] == ["light", "thrown"]
    assert "traits" not in change.edited_payload
    approve(change, club_admin)
    item = Item.objects.get(name="Dart")
    assert tag_names(item) == ["light", "thrown"]
    assert item.description == "Small\n\nrange 20/60"

"""A90: agents propose a new tag, retiring a tag and deleting an unused tag."""

import pytest

from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable
from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from agent_access.previews import preview_for
from agent_access.services.bulk import bulk_approve
from agent_access.services.changes import approve, reject, undo
from agent_access.tokens import create_token
from downtime.models import AdventureChoice, AdventurePrompt, DowntimeAction
from items.models import Item, ItemTag
from items.tests.factories import make_enchantment, make_item_tag
from shops.models import Shop, ShopBuyTagEntry, ShopDepartment

pytestmark = [pytest.mark.story("A90"), pytest.mark.django_db]


@pytest.fixture
def admin_connection(club_admin, club):
    # The MCP endpoint serves game masters, so the admin is one too.
    club.memberships.filter(user=club_admin).update(is_game_master=True)
    return create_token(club_admin, club, "Admin agent")


def propose(club, connection, kind, name):
    k = get_kind(kind)
    cleaned = k.validate(club, {"name": name})
    return ProposedChange.objects.create(
        club=club,
        connection=connection,
        kind=kind,
        payload=cleaned,
        before=k.snapshot(club, cleaned),
        status="pending",
    )


def test_create_stores_lower_case_and_undoes(club, club_admin, gm_connection):
    change = propose(club, gm_connection[0], "tag_create", "  Rope ")
    assert change.payload == {"name": "rope"}
    approve(change, club_admin)
    tag = ItemTag.objects.get(club=club, name="rope")
    undo(change, club_admin)
    assert not ItemTag.objects.filter(pk=tag.pk).exists()


def test_create_undo_refused_when_tag_in_use(club, club_admin, gm_connection):
    change = propose(club, gm_connection[0], "tag_create", "rope")
    approve(change, club_admin)
    Item.objects.create(club=club, name="Cord", value_cp=1).tags.add(
        ItemTag.objects.get(name="rope")
    )
    with pytest.raises(ChangeNotUndoable):
        undo(change, club_admin)


def test_create_existing_name_refused_at_proposal_and_approval(club, club_admin, gm_connection):
    make_item_tag(club, "rope", retired=True)
    with pytest.raises(ChangeInvalid):
        get_kind("tag_create").validate(club, {"name": "ROPE"})
    change = propose(club, gm_connection[0], "tag_create", "chain")
    make_item_tag(club, "Chain")
    with pytest.raises(ChangeInvalid):
        approve(change, club_admin)
    change.refresh_from_db()
    assert change.status == "pending"


def test_create_refuses_unknown_key_blank_and_long(club):
    kind = get_kind("tag_create")
    for raw in ({"name": "a", "color": "red"}, {"name": "  "}, {"name": "x" * 41}):
        with pytest.raises(ChangeInvalid):
            kind.validate(club, raw)


def test_retire_and_undo(club, club_admin, admin_connection):
    tag = make_item_tag(club, "rope")
    Item.objects.create(club=club, name="Cord", value_cp=1).tags.add(tag)
    change = propose(club, admin_connection[0], "tag_retire", "ROPE")
    assert change.before["items"] == 1
    rows = {r.label: r for r in get_kind("tag_retire").diff(change)}
    assert rows["Items that keep it"].after == "1"
    approve(change, club_admin)
    tag.refresh_from_db()
    assert tag.retired
    undo(change, club_admin)
    tag.refresh_from_db()
    assert not tag.retired


def test_retire_refused_when_retired_or_gated(club, admin_connection):
    make_item_tag(club, "old", retired=True)
    with pytest.raises(ChangeInvalid):
        get_kind("tag_retire").validate(club, {"name": "old"})
    gated = make_item_tag(club, "gated")
    _gate(club, gated)
    with pytest.raises(ChangeInvalid, match="gates the adventure choice"):
        get_kind("tag_retire").validate(club, {"name": "gated"})


def _gate(club, tag):
    action = DowntimeAction.objects.create(club=club, name="Act", cost=1)
    prompt = AdventurePrompt.objects.create(action=action, text="P", order=1, is_root=True)
    AdventureChoice.objects.create(
        prompt=prompt, label="Go", order=1, gate_kind="tag", gate_tag=tag, next_prompt=prompt
    )


def _shop(club):
    return Shop.objects.create(club=club, name="Shop")


def _use_item(club, tag):
    Item.objects.create(club=club, name="Cord", value_cp=1).tags.add(tag)


def _use_retired_item(club, tag):
    item = Item.objects.create(club=club, name="Cord", value_cp=1, retired=True)
    item.tags.add(tag)


def _enchantment(field):
    def use(club, tag):
        make_enchantment(club, **{field: [tag]})

    return use


def _use_department(club, tag):
    ShopDepartment.objects.create(shop=_shop(club), tag=tag, position=1)


def _use_buy_entry(club, tag):
    ShopBuyTagEntry.objects.create(shop=_shop(club), tag=tag)


USES = {
    "item": _use_item,
    "retired_item": _use_retired_item,
    "tags_added": _enchantment("tags_added"),
    "tags_removed": _enchantment("tags_removed"),
    "require_all": _enchantment("require_all"),
    "require_any": _enchantment("require_any"),
    "require_none": _enchantment("require_none"),
    "department": _use_department,
    "buy_entry": _use_buy_entry,
    "gate": _gate,
}


@pytest.mark.parametrize("use", sorted(USES))
def test_delete_refused_for_each_use_at_proposal_and_approval(
    use, club, club_admin, admin_connection
):
    tag = make_item_tag(club, "rope")
    change = propose(club, admin_connection[0], "tag_delete", "rope")
    USES[use](club, tag)
    with pytest.raises(ChangeInvalid, match="Cannot"):
        approve(change, club_admin)
    change.refresh_from_db()
    assert change.status == "pending"
    assert ItemTag.objects.filter(pk=tag.pk).exists()
    with pytest.raises(ChangeInvalid):
        get_kind("tag_delete").validate(club, {"name": "rope"})


PENDING = {
    "item_create": {"name": "Cord", "tags": ["Rope"]},
    "item_update": {"name": "Cord", "tags": ["rope"]},
    "enchantment_create": {"require_any": ["rope"]},
    "shop_stock_update": {"departments": ["ROPE"]},
    "shop_stock_update_buy": {"buy": [{"tag": "rope"}]},
    "tag_retire": {"name": "rope"},
}


@pytest.mark.parametrize("name", sorted(PENDING))
def test_delete_refused_when_other_pending_proposal_names_tag(
    name, club, club_admin, admin_connection
):
    make_item_tag(club, "rope")
    ProposedChange.objects.create(
        club=club,
        connection=admin_connection[0],
        kind=name.removesuffix("_buy"),
        payload=PENDING[name],
        status="pending",
    )
    with pytest.raises(ChangeInvalid, match="pending proposal"):
        get_kind("tag_delete").validate(club, {"name": "rope"})


def test_delete_ignores_other_tag_delete_and_bundle_parent(club, admin_connection):
    make_item_tag(club, "rope")
    for kind in ("tag_delete", "bundle"):
        ProposedChange.objects.create(
            club=club,
            connection=admin_connection[0],
            kind=kind,
            payload={"name": "rope", "tags": ["rope"]},
            status="pending",
        )
    assert get_kind("tag_delete").validate(club, {"name": "rope"}) == {"name": "rope"}


def test_delete_and_undo_restore_name_color_and_retired(club, club_admin, admin_connection):
    make_item_tag(club, "rope", color="red", retired=True)
    change = propose(club, admin_connection[0], "tag_delete", "rope")
    rows = get_kind("tag_delete").diff(change)
    assert rows[0] == ("Tag", "rope", "— (deleted)")
    assert "nothing" in rows[1].before
    approve(change, club_admin)
    assert not ItemTag.objects.filter(club=club, name="rope").exists()
    undo(change, club_admin)
    tag = ItemTag.objects.get(club=club, name="rope")
    assert (tag.color, tag.retired) == ("red", True)


def test_delete_undo_refused_when_name_taken(club, club_admin, admin_connection):
    make_item_tag(club, "rope")
    change = propose(club, admin_connection[0], "tag_delete", "rope")
    approve(change, club_admin)
    make_item_tag(club, "rope")
    with pytest.raises(ChangeNotUndoable):
        undo(change, club_admin)


def test_reject_changes_nothing(club, club_admin, admin_connection):
    tag = make_item_tag(club, "rope")
    change = propose(club, admin_connection[0], "tag_delete", "rope")
    reject(change, club_admin, "no")
    assert ItemTag.objects.filter(pk=tag.pk).exists()


def test_bulk_approve_all_three_kinds(club, club_admin, admin_connection):
    make_item_tag(club, "old")
    make_item_tag(club, "spare")
    ids = [
        propose(club, admin_connection[0], "tag_create", "new").pk,
        propose(club, admin_connection[0], "tag_retire", "old").pk,
        propose(club, admin_connection[0], "tag_delete", "spare").pk,
    ]
    result = bulk_approve(club, ids, club_admin)
    assert len(result.approved) == 3
    assert ItemTag.objects.get(club=club, name="old").retired
    assert ItemTag.objects.filter(club=club, name="new").exists()
    assert not ItemTag.objects.filter(club=club, name="spare").exists()


def test_review_page_preview_does_not_break(club, admin_connection):
    make_item_tag(club, "rope")
    change = propose(club, admin_connection[0], "tag_delete", "rope")
    preview_for(change)


def test_gm_connection_proposes_create_only(call, club, gm_connection):
    make_item_tag(club, "rope")
    err, res = call(gm_connection[1], "propose_tag", name="Chain")
    assert not err
    change = ProposedChange.objects.get(kind="tag_create")
    assert change.payload == {"name": "chain"}
    for tool in ("propose_tag_retire", "propose_tag_delete"):
        err, res = call(gm_connection[1], tool, name="rope")
        assert err
        assert "club admin" in res["content"][0]["text"]
    assert ProposedChange.objects.count() == 1


def test_admin_connection_proposes_all_three(call, club, admin_connection):
    make_item_tag(club, "old")
    make_item_tag(club, "spare")
    for tool, name in (
        ("propose_tag", "new"),
        ("propose_tag_retire", "old"),
        ("propose_tag_delete", "spare"),
    ):
        err, _ = call(admin_connection[1], tool, name=name)
        assert not err
    err, res = call(admin_connection[1], "propose_tag_delete", name="spare")
    assert not err
    assert res["structuredContent"]["created"] is False


def test_game_master_cannot_approve(club, game_master, admin_connection, client):
    make_item_tag(club, "spare")
    change = propose(club, admin_connection[0], "tag_delete", "spare")
    client.force_login(game_master)
    client.post(f"/{club.slug}/agent/changes/{change.pk}/approve/")
    change.refresh_from_db()
    assert change.status == "pending"


def test_app_admin_still_deletes_used_tag(club, club_admin, login):
    tag = make_item_tag(club, "rope")
    _use_item(club, tag)
    client = login(club_admin)
    from django.urls import reverse

    client.post(reverse("items:tag_delete", kwargs={"pk": tag.pk, "club_slug": club.slug}))
    assert not ItemTag.objects.filter(pk=tag.pk).exists()

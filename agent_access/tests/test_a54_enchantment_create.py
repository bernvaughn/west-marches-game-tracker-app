"""A54: propose a new enchantment (create)."""

import pytest

from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.base import ChangeNotUndoable
from agent_access.change_kinds.enchantment import ENCHANTMENT_FIELDS
from agent_access.models import ProposedChange
from agent_access.previews import COIN_UNIT_SENTENCE
from agent_access.services.changes import approve, undo
from items.enchanting import get_or_create_generated_item
from items.models import Enchantment, Item, ItemTag
from shops.models import Shop, ShopEnchantment

pytestmark = [pytest.mark.story("A54"), pytest.mark.django_db]

FULL = {
    "name_pattern": "{base} of Fire",
    "flat_cp": 2500,
    "rarity": "rare",
    "description": "Burns.",
    "traits": "Fire",
    "gm_details": "Secret.",
    "tags_added": ["magic"],
    "tags_removed": ["plain"],
    "require_all": ["weapon"],
    "require_any": ["sword", "axe"],
    "require_none": ["ranged"],
    "no_starting_equipment": True,
    "cannot_be_removed": True,
    "choice_label": "Element",
    "choices": ["Fire", "Cold"],
}


@pytest.fixture
def tags(club):
    return {
        n: ItemTag.objects.create(club=club, name=n)
        for n in ("Magic", "Plain", "Weapon", "Sword", "Axe", "Ranged")
    }


def propose(call, secret, **kw):
    return call(secret, "propose_enchantment", **kw)


def approved(call, gm_connection, club_admin, **kw):
    err, res = propose(call, gm_connection[1], **{"name_pattern": "{base} +1", **kw})
    assert not err, res
    change = ProposedChange.objects.get(pk=res["structuredContent"]["proposed_change_id"])
    return approve(change, club_admin)


def test_propose_is_pending(call, gm_connection, tags):
    err, res = propose(call, gm_connection[1], **{**FULL, "require_any": ["SWORD", "axe"]})
    assert not err, res
    change = ProposedChange.objects.get()
    assert change.kind == "enchantment_create" and change.status == "pending"
    assert change.payload["require_any"] == ["Sword", "Axe"]
    assert not Enchantment.objects.exists()


def test_approve_creates_all_fields(call, gm_connection, club_admin, club, tags):
    _, secret = gm_connection
    err, res = propose(call, secret, **FULL)
    assert not err, res
    change = ProposedChange.objects.get()
    approve(change, club_admin)
    ench = Enchantment.objects.get()
    assert ench.club == club
    for field in ("name_pattern", "flat_cp", "rarity", "description", "gm_details"):
        assert getattr(ench, field) == FULL[field]
    assert ench.traits == "Fire"
    assert ench.no_starting_equipment and ench.cannot_be_removed
    assert (ench.choice_label, ench.choices) == ("Element", ["Fire", "Cold"])
    assert sorted(ench.tags_added.values_list("name", flat=True)) == ["Magic"]
    assert sorted(ench.tags_removed.values_list("name", flat=True)) == ["Plain"]
    assert sorted(ench.require_all.values_list("name", flat=True)) == ["Weapon"]
    assert sorted(ench.require_any.values_list("name", flat=True)) == ["Axe", "Sword"]
    assert sorted(ench.require_none.values_list("name", flat=True)) == ["Ranged"]
    change.refresh_from_db()
    assert change.target_id == ench.pk


@pytest.mark.parametrize(
    "bad",
    [
        {"name_pattern": "Plain"},
        {"name_pattern": "{base} {base}"},
        {"tags_added": ["Nope"]},
        {"rarity": "shiny"},
        {"flat_cp": -1},
        {"choices": ["A"]},
    ],
)
def test_refused_at_propose(call, gm_connection, tags, bad):
    err, _ = propose(call, gm_connection[1], **{"name_pattern": "{base} +1", **bad})
    assert err
    assert not ProposedChange.objects.exists()


def test_retired_tag_refused(call, gm_connection, tags):
    tags["Magic"].retired = True
    tags["Magic"].save()
    err, _ = propose(call, gm_connection[1], name_pattern="{base} +1", tags_added=["Magic"])
    assert err


def test_unknown_key_refused(club):
    from agent_access.change_kinds.base import ChangeInvalid

    with pytest.raises(ChangeInvalid, match="Unknown fields"):
        get_kind("enchantment_create").validate(club, {"name_pattern": "{base} +1", "x": 1})


def test_name_clash_refused_case_insensitive_and_retired(call, gm_connection, club):
    Enchantment.objects.create(club=club, name_pattern="{base} Plus", retired=True)
    err, _ = propose(call, gm_connection[1], name_pattern="{BASE} plus")
    assert err
    assert not ProposedChange.objects.exists()


def test_refused_at_apply_tag_retired(call, gm_connection, club_admin, tags):
    err, _ = propose(call, gm_connection[1], name_pattern="{base} +1", tags_added=["Magic"])
    assert not err
    tags["Magic"].retired = True
    tags["Magic"].save()
    change = ProposedChange.objects.get()
    with pytest.raises(Exception, match="Magic"):
        approve(change, club_admin)
    change.refresh_from_db()
    assert change.status == "pending" and not Enchantment.objects.exists()


def test_refused_at_apply_name_clash(call, gm_connection, club_admin, club):
    err, _ = propose(call, gm_connection[1], name_pattern="{base} +1")
    assert not err
    Enchantment.objects.create(club=club, name_pattern="{base} +1")
    change = ProposedChange.objects.get()
    with pytest.raises(Exception, match="already exists"):
        approve(change, club_admin)
    change.refresh_from_db()
    assert change.status == "pending"


def test_undo_unused(call, gm_connection, club_admin):
    change = approved(call, gm_connection, club_admin)
    undo(change, club_admin)
    assert not Enchantment.objects.exists()


def test_undo_refused_when_edited(call, gm_connection, club_admin):
    change = approved(call, gm_connection, club_admin)
    Enchantment.objects.update(flat_cp=99)
    with pytest.raises(ChangeNotUndoable, match="changed"):
        undo(change, club_admin)
    assert Enchantment.objects.exists()


def test_undo_refused_with_generated_item(call, gm_connection, club_admin, club):
    change = approved(call, gm_connection, club_admin)
    base = Item.objects.create(club=club, name="Sword", value_cp=100)
    get_or_create_generated_item(base, Enchantment.objects.get(), "")
    with pytest.raises(ChangeNotUndoable, match="generated item"):
        undo(change, club_admin)
    assert Enchantment.objects.exists()


def test_undo_refused_with_shop_line(call, gm_connection, club_admin, club):
    change = approved(call, gm_connection, club_admin)
    shop = Shop.objects.create(club=club, name="Smith")
    ShopEnchantment.objects.create(shop=shop, enchantment=Enchantment.objects.get())
    with pytest.raises(ChangeNotUndoable, match="shop line"):
        undo(change, club_admin)
    assert Enchantment.objects.exists()


def test_idempotency_key_and_dedupe(call, gm_connection):
    _, secret = gm_connection
    _, a = propose(call, secret, name_pattern="{base} +1", idempotency_key="k")
    _, b = propose(call, secret, name_pattern="{base} +2", idempotency_key="k")
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )
    _, c = propose(call, secret, name_pattern="{BASE} +1")
    assert c["structuredContent"]["created"] is False
    assert ProposedChange.objects.count() == 1


def test_pending_cap(call, gm_connection):
    _, secret = gm_connection
    for i in range(20):
        err, _ = propose(call, secret, name_pattern=f"{{base}} +{i}")
        assert not err
    err, _ = propose(call, secret, name_pattern="{base} +99")
    assert err


def test_note_and_key_limits(call, gm_connection):
    _, secret = gm_connection
    err, _ = propose(call, secret, name_pattern="{base} +1", note="n" * 2000)
    assert not err
    err, _ = propose(call, secret, name_pattern="{base} +2", note="n" * 2001)
    assert err
    err, _ = propose(call, secret, name_pattern="{base} +3", idempotency_key="k" * 200)
    assert not err
    err, _ = propose(call, secret, name_pattern="{base} +4", idempotency_key="k" * 201)
    assert err


def test_description_and_diff(mcp_raw, gm_connection, club_admin, call):
    _, secret = gm_connection
    resp = mcp_raw(
        secret,
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers={"HTTP_HOST": "testserver"},
    ).json()
    tool = next(t for t in resp["result"]["tools"] if t["name"] == "propose_enchantment")
    assert COIN_UNIT_SENTENCE in tool["description"]
    err, _ = propose(call, secret, name_pattern="{base} +1")
    assert not err
    rows = get_kind("enchantment_create").diff(ProposedChange.objects.get())
    assert len(rows) == len(ENCHANTMENT_FIELDS)


def test_bundle_with_enchantments_child(call, gm_connection, club_admin):
    err, res = call(
        gm_connection[1],
        "propose_bundle",
        name="Fire",
        enchantments=[{"temp_id": "$e", "name_pattern": "{base} of Fire", "flat_cp": 100}],
    )
    assert not err, res
    change = ProposedChange.objects.get(pk=res["structuredContent"]["proposed_change_id"])
    approve(change, club_admin)
    assert Enchantment.objects.get().name_pattern == "{base} of Fire"
    undo(change, club_admin)
    assert not Enchantment.objects.exists()

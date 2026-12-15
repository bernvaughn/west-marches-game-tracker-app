"""A54: propose changes to an enchantment and retire one."""

import pytest

from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.base import ChangeInvalid, ChangeNotUndoable
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, undo
from items.models import Enchantment, Item
from items.tests.factories import make_enchantment, make_generated_item, make_item_tag
from ledger.models import LedgerEntry, LedgerLine
from ledger.services import item_quantities
from shops.models import Shop, ShopEnchantment

pytestmark = [pytest.mark.story("A54"), pytest.mark.django_db]


@pytest.fixture
def sword(club):
    return Item.objects.create(club=club, name="Longsword", value_cp=1500)


@pytest.fixture
def blade(club):
    return make_item_tag(club, "Blade")


@pytest.fixture
def ench(club):
    return make_enchantment(club, flat_cp=1000)


def propose_update(mcp, secret, **kw):
    return mcp(secret, "propose_enchantment_update", **kw)


def change_for(club, kind, payload, connection):
    """Validate, snapshot and store a pending change the way the tools do."""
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


def refused(club, kind, payload):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind).validate(club, payload)
    return str(exc.value)


def test_tool_proposes_only_given_keys(mcp, gm_connection, ench):
    _, res = propose_update(mcp, gm_connection[1], enchantment_id=ench.pk, flat_cp=2500)
    assert not res.get("isError")
    change = ProposedChange.objects.get()
    assert change.kind == "enchantment_update"
    assert change.payload == {"enchantment_id": ench.pk, "flat_cp": 2500}
    ench.refresh_from_db()
    assert ench.flat_cp == 1000


def test_update_validate_refusals(club, other_club, ench, blade):
    other = make_enchantment(club, name_pattern="{base} +2")
    foreign = make_enchantment(other_club)
    assert "No enchantment with id" in refused(club, "enchantment_update", {"enchantment_id": 9999})
    assert "No enchantment with id" in refused(
        club, "enchantment_update", {"enchantment_id": foreign.pk, "flat_cp": 1}
    )
    assert "At least one field" in refused(club, "enchantment_update", {"enchantment_id": ench.pk})
    assert "Unknown fields" in refused(
        club, "enchantment_update", {"enchantment_id": ench.pk, "bogus": 1}
    )
    assert "Unknown tag" in refused(
        club, "enchantment_update", {"enchantment_id": ench.pk, "tags_added": ["Nope"]}
    )
    assert "already exists" in refused(
        club, "enchantment_update", {"enchantment_id": ench.pk, "name_pattern": "{base} +2"}
    )
    assert other.pk
    # Effective rule: choices are set, so removing the label is refused.
    choosy = make_enchantment(
        club, name_pattern="{base} Ward", choices=["Fire"], choice_label="Element"
    )
    assert "choice label is required" in refused(
        club, "enchantment_update", {"enchantment_id": choosy.pk, "choice_label": ""}
    )
    assert "choice label is required" in refused(
        club, "enchantment_update", {"enchantment_id": ench.pk, "choices": ["A"]}
    )


def test_update_refuses_generated_name_clash(club, ench, sword):
    make_generated_item(sword, ench)
    Item.objects.create(club=club, name="Longsword +9")
    msg = refused(
        club, "enchantment_update", {"enchantment_id": ench.pk, "name_pattern": "{base} +9"}
    )
    assert msg == (
        '"Longsword +9" already exists as an item in this club; '
        "change the enchantment's name pattern."
    )


def test_approve_changes_only_given_fields(gm_connection, club, club_admin, ench, sword, blade):
    gen = make_generated_item(sword, ench)
    change = change_for(
        club,
        "enchantment_update",
        {
            "enchantment_id": ench.pk,
            "name_pattern": "{base} +3",
            "flat_cp": 3000,
            "tags_added": ["Blade"],
        },
        gm_connection[0],
    )
    approve(change, club_admin)
    ench.refresh_from_db()
    assert ench.rarity == "uncommon"
    assert ench.flat_cp == 3000
    gen.refresh_from_db()
    assert gen.name == "Longsword +3"
    assert gen.value_cp == 1500 + 3000
    assert list(gen.tags.values_list("name", flat=True)) == ["Blade"]


def test_apply_refuses_when_changed_since_proposal(gm_connection, club, club_admin, ench):
    change = change_for(
        club, "enchantment_update", {"enchantment_id": ench.pk, "flat_cp": 5}, gm_connection[0]
    )
    Enchantment.objects.filter(pk=ench.pk).update(description="edited")
    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)
    ench.refresh_from_db()
    assert ench.flat_cp == 1000


def test_apply_refuses_clash_that_appeared_later(gm_connection, club, club_admin, ench, sword):
    gen = make_generated_item(sword, ench)
    change = change_for(
        club,
        "enchantment_update",
        {"enchantment_id": ench.pk, "name_pattern": "{base} +7"},
        gm_connection[0],
    )
    Item.objects.create(club=club, name="Longsword +7")
    with pytest.raises(ChangeInvalid, match="already exists as an item"):
        approve(change, club_admin)
    ench.refresh_from_db()
    gen.refresh_from_db()
    assert ench.name_pattern == "{base} +1"
    assert gen.name == "Longsword +1"
    change.refresh_from_db()
    assert change.status == "pending"


def test_undo_restores_fields_and_tags(gm_connection, club, club_admin, ench, sword, blade):
    gen = make_generated_item(sword, ench)
    change = change_for(
        club,
        "enchantment_update",
        {"enchantment_id": ench.pk, "name_pattern": "{base} +3", "tags_added": ["Blade"]},
        gm_connection[0],
    )
    approve(change, club_admin)
    change.refresh_from_db()
    undo(change, club_admin)
    ench.refresh_from_db()
    gen.refresh_from_db()
    assert ench.name_pattern == "{base} +1"
    assert not ench.tags_added.exists()
    assert gen.name == "Longsword +1"
    assert not gen.tags.exists()


def test_undo_refuses_after_later_edit(gm_connection, club, club_admin, ench):
    change = change_for(
        club, "enchantment_update", {"enchantment_id": ench.pk, "flat_cp": 5}, gm_connection[0]
    )
    approve(change, club_admin)
    change.refresh_from_db()
    Enchantment.objects.filter(pk=ench.pk).update(description="later")
    with pytest.raises(ChangeNotUndoable, match="edited after"):
        undo(change, club_admin)
    ench.refresh_from_db()
    assert ench.flat_cp == 5


def test_update_diff_rows(gm_connection, club, ench, sword):
    make_generated_item(sword, ench)
    shop = Shop.objects.create(club=club, name="Smith")
    ShopEnchantment.objects.create(shop=shop, enchantment=ench)
    change = change_for(
        club, "enchantment_update", {"enchantment_id": ench.pk, "flat_cp": 2000}, gm_connection[0]
    )
    rows = {r.label: r for r in get_kind("enchantment_update").diff(change)}
    assert set(rows) == {"Flat price", "Generated items re-synced", "Shop lines affected"}
    assert rows["Generated items re-synced"].after == "1"
    assert rows["Shop lines affected"].after == "1"


def test_retire_tool_proposes(mcp, gm_connection, ench):
    _, res = mcp(gm_connection[1], "propose_enchantment_retire", enchantment_id=ench.pk)
    assert not res.get("isError")
    change = ProposedChange.objects.get()
    assert change.kind == "enchantment_retire"
    ench.refresh_from_db()
    assert not ench.retired


def test_retire_keeps_held_items_and_shop_lines(
    gm_connection, club, club_admin, ench, sword, character
):
    gen = make_generated_item(sword, ench)
    entry = LedgerEntry.objects.create(
        club=club, character=character, kind=LedgerEntry.Kind.AWARD, note="gift"
    )
    LedgerLine.objects.create(entry=entry, item=gen, quantity=1)
    shop = Shop.objects.create(club=club, name="Smith")
    ShopEnchantment.objects.create(shop=shop, enchantment=ench)
    change = change_for(club, "enchantment_retire", {"enchantment_id": ench.pk}, gm_connection[0])
    approve(change, club_admin)
    ench.refresh_from_db()
    gen.refresh_from_db()
    assert ench.retired and gen.retired
    assert item_quantities(character).get(gen.pk, 0) == 1
    assert ShopEnchantment.objects.filter(enchantment=ench).exists()
    change.refresh_from_db()
    undo(change, club_admin)
    ench.refresh_from_db()
    gen.refresh_from_db()
    assert not ench.retired and not gen.retired


def test_retire_refuses_already_retired(club):
    old = make_enchantment(club, name_pattern="{base} Old", retired=True)
    assert "already retired" in refused(club, "enchantment_retire", {"enchantment_id": old.pk})
    assert "Unknown fields" in refused(
        club, "enchantment_retire", {"enchantment_id": old.pk, "flat_cp": 1}
    )


def test_retire_stale_and_undo_checks(gm_connection, club, club_admin, ench):
    change = change_for(club, "enchantment_retire", {"enchantment_id": ench.pk}, gm_connection[0])
    Enchantment.objects.filter(pk=ench.pk).update(description="edited")
    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)
    ench.refresh_from_db()
    change = change_for(club, "enchantment_retire", {"enchantment_id": ench.pk}, gm_connection[0])
    approve(change, club_admin)
    change.refresh_from_db()
    Enchantment.objects.filter(pk=ench.pk).update(description="later")
    with pytest.raises(ChangeNotUndoable, match="edited after"):
        undo(change, club_admin)


def test_retire_diff_rows(gm_connection, club, ench, sword):
    make_generated_item(sword, ench)
    change = change_for(club, "enchantment_retire", {"enchantment_id": ench.pk}, gm_connection[0])
    rows = {r.label: r for r in get_kind("enchantment_retire").diff(change)}
    assert rows["Retired"].after == "Yes"
    assert rows["Generated items retired"].after.startswith("1")
    assert "Shop lines affected" in rows

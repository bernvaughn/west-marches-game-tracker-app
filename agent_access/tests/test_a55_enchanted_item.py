"""Tests for the enchanted_item_create kind and the propose_enchanted_item tool (A55)."""

import pytest

from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable
from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, undo
from items.enchanting import EnchantingError, get_or_create_generated_item
from items.models import Enchantment, Item
from items.tests.factories import make_enchantment, make_item_tag
from shops.models import Shop, ShopStock

pytestmark = [pytest.mark.story("A55"), pytest.mark.django_db]


@pytest.fixture
def sword(club):
    return Item.objects.create(club=club, name="Longsword", value_cp=1500)


@pytest.fixture
def plus_one(club):
    return make_enchantment(club, flat_cp=1000)


def _kind():
    return get_kind("enchanted_item_create")


def _payload(base, ench, **extra):
    return {"base_item_id": base.pk, "enchantment_id": ench.pk, **extra}


def _propose(gm_connection, payload):
    from agent_access.services.changes import propose

    return propose(gm_connection[0], "enchanted_item_create", payload)


def _make_pending(club, gm_connection, payload):
    cleaned = _kind().validate(club, payload)
    return ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="enchanted_item_create",
        payload=cleaned,
        status=ProposedChange.Status.PENDING,
    )


def service_message(base, ench, choice=""):
    with pytest.raises(EnchantingError) as exc:
        get_or_create_generated_item(base, ench, choice)
    return str(exc.value)


def test_tool_proposes_pending_change(mcp, gm_connection, club, sword, club_admin):
    ench = make_enchantment(club, name_pattern="{base} of Warding", choices=["Fire", "Cold"])
    _, secret = gm_connection
    status, body = mcp(
        secret,
        "propose_enchanted_item",
        base_item_id=sword.pk,
        enchantment_id=ench.pk,
        choice="fire",
    )
    assert status == 200 and not body.get("isError"), body
    change = ProposedChange.objects.get()
    assert change.status == ProposedChange.Status.PENDING
    assert change.payload == {
        "base_item_id": sword.pk,
        "enchantment_id": ench.pk,
        "choice": "Fire",
    }
    assert not Item.objects.filter(enchantment__isnull=False).exists()


def test_approve_creates_item_through_service(club, gm_connection, club_admin, sword, plus_one):
    tag = make_item_tag(club, "Weapon")
    sword.tags.add(tag)
    change = _make_pending(club, gm_connection, _payload(sword, plus_one))
    approve(change, club_admin)
    change.refresh_from_db()
    item = Item.objects.get(base_item=sword, enchantment=plus_one)
    assert item.name == "Longsword +1"
    assert item.value_cp == 1500 + 1000 * sword.value_units
    assert list(item.tags.all()) == [tag]
    assert change.applied["created"] is True
    assert change.applied["item_id"] == item.pk
    assert change.target == item


def test_approve_reuses_existing_item(club, gm_connection, club_admin, sword, plus_one):
    existing = get_or_create_generated_item(sword, plus_one)
    change = _make_pending(club, gm_connection, _payload(sword, plus_one))
    approve(change, club_admin)
    change.refresh_from_db()
    assert change.applied["created"] is False
    assert change.applied["item_id"] == existing.pk
    assert Item.objects.filter(enchantment=plus_one).count() == 1


@pytest.fixture
def refusal_cases(club, other_club, sword, plus_one):
    weapon = make_item_tag(club, "Weapon")
    needs_weapon = make_enchantment(club, name_pattern="{base} Bane", require_all=[weapon])
    choosy = make_enchantment(club, name_pattern="{base} Ward", choices=["Fire"])
    retired_ench = make_enchantment(club, name_pattern="{base} Old", retired=True)
    retired_base = Item.objects.create(club=club, name="Rusty", retired=True)
    magic = Item.objects.create(club=club, name="Wand", rarity="rare")
    container = Item.objects.create(club=club, name="Chest", is_container=True)
    Item.objects.create(club=club, name="Longsword +1")
    return [
        (sword, needs_weapon, ""),
        (magic, plus_one, ""),
        (container, plus_one, ""),
        (retired_base, plus_one, ""),
        (sword, retired_ench, ""),
        (sword, choosy, ""),
        (sword, choosy, "Acid"),
        (sword, plus_one, "Odd"),
        (sword, plus_one, ""),
    ]


def test_refusals_match_service(club, refusal_cases):
    for base, ench, choice in refusal_cases:
        expected = service_message(base, ench, choice)
        with pytest.raises(ChangeInvalid) as exc:
            _kind().validate(club, _payload(base, ench, choice=choice))
        assert str(exc.value) == expected


def test_name_clash_with_retired_item(club, sword, plus_one):
    Item.objects.create(club=club, name="Longsword +1", retired=True)
    with pytest.raises(ChangeInvalid, match="already exists"):
        _kind().validate(club, _payload(sword, plus_one))


def test_shape_refusals(club, other_club, sword, plus_one):
    foreign = Item.objects.create(club=other_club, name="Foreign")
    for raw, text in [
        ({"base_item_id": 999999, "enchantment_id": plus_one.pk}, "not found"),
        ({"base_item_id": foreign.pk, "enchantment_id": plus_one.pk}, "not found"),
        (_payload(sword, plus_one, extra=1), "Unknown fields"),
        ({"base_item_ref": "$a", "enchantment_id": plus_one.pk}, "only inside propose_bundle"),
        ({"base_item_id": True, "enchantment_id": plus_one.pk}, "whole number"),
        (_payload(sword, plus_one, choice=5), "string"),
    ]:
        with pytest.raises(ChangeInvalid, match=text):
            _kind().validate(club, raw)


def test_stale_at_approval_refuses(club, gm_connection, club_admin, sword, plus_one):
    change = _make_pending(club, gm_connection, _payload(sword, plus_one))
    Item.objects.filter(pk=sword.pk).update(retired=True)
    sword.refresh_from_db()
    expected = service_message(sword, plus_one)
    with pytest.raises(ChangeInvalid) as exc:
        approve(change, club_admin)
    assert expected in str(exc.value)
    assert not Item.objects.filter(enchantment=plus_one).exists()


def _approved(club, gm_connection, club_admin, base, ench, choice=""):
    change = _make_pending(club, gm_connection, _payload(base, ench, choice=choice))
    approve(change, club_admin)
    change.refresh_from_db()
    return change


def test_undo_deletes_created_unused_item(club, gm_connection, club_admin, sword, plus_one):
    change = _approved(club, gm_connection, club_admin, sword, plus_one)
    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert not Item.objects.filter(enchantment=plus_one).exists()


def test_undo_leaves_reused_item(club, gm_connection, club_admin, sword, plus_one):
    existing = get_or_create_generated_item(sword, plus_one)
    change = _approved(club, gm_connection, club_admin, sword, plus_one)
    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert Item.objects.filter(pk=existing.pk).exists()


def test_undo_refuses_when_referenced(club, gm_connection, club_admin, sword, plus_one):
    change = _approved(club, gm_connection, club_admin, sword, plus_one)
    shop = Shop.objects.create(club=club, name="S")
    ShopStock.objects.create(shop=shop, item_id=change.applied["item_id"])
    with pytest.raises(ChangeNotUndoable, match="referenced"):
        undo(change, club_admin)
    assert Item.objects.filter(pk=change.applied["item_id"]).exists()


def test_undo_refuses_when_item_changed(club, gm_connection, club_admin, sword, plus_one):
    change = _approved(club, gm_connection, club_admin, sword, plus_one)
    Enchantment.objects.filter(pk=plus_one.pk).update(flat_cp=5000)
    Item.objects.filter(pk=change.applied["item_id"]).update(value_cp=6500)
    with pytest.raises(ChangeNotUndoable, match="changed after"):
        undo(change, club_admin)


def test_diff_pending_and_approved(club, gm_connection, club_admin, sword, plus_one):
    change = _make_pending(club, gm_connection, _payload(sword, plus_one))
    rows = {r.label: r.after for r in _kind().diff(change)}
    assert rows["Name"] == "Longsword +1"
    assert rows["Base item"] == "Longsword"
    assert rows["Enchantment"] == "{base} +1"
    assert rows["Choice"] == "—"
    assert "2500 cp" in rows["Value"]
    assert rows["Result"] == "New item"
    change = approve(change, club_admin)
    change.refresh_from_db()
    rows = {r.label: r.after for r in _kind().diff(change)}
    assert rows["Result"] == "Created"
    assert rows["Name"] == "Longsword +1"


def test_diff_pending_existing_and_ref(club, gm_connection, sword, plus_one):
    existing = get_or_create_generated_item(sword, plus_one)
    change = _make_pending(club, gm_connection, _payload(sword, plus_one))
    rows = {r.label: r.after for r in _kind().diff(change)}
    assert f"item_id={existing.pk}" in rows["Result"]
    change.payload = {"base_item_ref": "$s", "enchantment_id": plus_one.pk, "choice": ""}
    rows = {r.label: r.after for r in _kind().diff(change)}
    assert rows["Base item"] == "$s"
    assert rows["Name"] == "—"


def test_validate_tool_returns_valid_and_diff(mcp, gm_connection, sword, plus_one):
    _, secret = gm_connection
    _, body = mcp(
        secret,
        "validate",
        kind="enchanted_item_create",
        payload=_payload(sword, plus_one),
    )
    data = body["structuredContent"]
    assert data["valid"] is True
    assert data["cleaned"]["choice"] == ""
    assert "diff" in str(data)


def test_bundle_stock_line_refs_enchanted_item(club, gm_connection, club_admin, sword, plus_one):
    shop = Shop.objects.create(club=club, name="Smithy", sell_percent=100, buy_percent=50)
    children = [
        {
            "temp_id": "$ls1",
            "kind": "enchanted_item_create",
            "payload": _payload(sword, plus_one),
        },
        {
            "temp_id": "$stock1",
            "kind": "shop_stock_update",
            "payload": {
                "shop_id": shop.pk,
                "lines": [{"action": "add", "item_ref": "$ls1", "quantity": 2}],
            },
        },
    ]
    change, _ = propose_bundle_svc(gm_connection[0], children, name="Smithy stock")
    stock_child = change.children.get(temp_id="$stock1")
    assert stock_child.payload["lines"][0]["item_ref"] == "$ls1"
    assert not Item.objects.filter(enchantment=plus_one).exists()

    change = approve(change, club_admin)
    change.refresh_from_db()
    generated = Item.objects.get(base_item=sword, enchantment=plus_one)
    assert ShopStock.objects.get(shop=shop).item == generated

    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert not ShopStock.objects.filter(shop=shop).exists()
    assert not Item.objects.filter(pk=generated.pk).exists()


def test_bundle_with_new_base_item_ref(club, gm_connection, club_admin, plus_one):
    children = [
        {"temp_id": "$sword", "kind": "item_create", "payload": {"name": "Shortsword"}},
        {
            "temp_id": "$ls1",
            "kind": "enchanted_item_create",
            "payload": {"base_item_ref": "$sword", "enchantment_id": plus_one.pk},
        },
    ]
    change, _ = propose_bundle_svc(gm_connection[0], children, name="New sword")
    assert change.children.get(temp_id="$ls1").payload["base_item_ref"] == "$sword"
    change = approve(change, club_admin)
    assert Item.objects.filter(name="Shortsword +1", base_item__name="Shortsword").exists()

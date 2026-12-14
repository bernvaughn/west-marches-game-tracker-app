"""Tests for a bundle shop with a buy list (story A71)."""

import pytest

from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.models import ProposedChange
from agent_access.services.changes import approve
from items.models import Item
from shops.models import Shop

pytestmark = [pytest.mark.django_db, pytest.mark.story("A71")]


def _item(temp="$ruby"):
    return {"temp_id": temp, "kind": "item_create", "payload": {"name": "Ruby", "value_cp": 100}}


def _shop(entries, temp="$shop", **extra):
    return {
        "temp_id": temp,
        "kind": "shop_create",
        "payload": {"name": "Jeweler", "buy_mode": "whitelist", "buy_list": entries, **extra},
    }


def test_item_ref_resolves_on_approval(club_admin, gm_connection):
    conn, _ = gm_connection
    children = [_item(), _shop([{"item_ref": "$ruby", "buy_percent": 120}])]
    change, _ = propose_bundle_svc(conn, children, name="Jeweler")
    assert not Shop.objects.exists()
    change = approve(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    shop = Shop.objects.get(name="Jeweler")
    ruby = Item.objects.get(name="Ruby")
    assert [(e.item_id, e.buy_percent) for e in shop.buy_entries.all()] == [(ruby.pk, 120)]
    assert shop.buy_mode == "whitelist"


def test_shop_child_waits_for_its_item(club_admin, gm_connection):
    conn, _ = gm_connection
    # The shop is listed first in the payload order only after its item.
    children = [_item(), _shop([{"item_ref": "$ruby"}])]
    change, _ = propose_bundle_svc(conn, children, name="Jeweler")
    shop_child = change.children.get(temp_id="$shop")
    assert "$ruby" in str(shop_child.payload)
    item_child = change.children.get(temp_id="$ruby")
    assert item_child.status == ProposedChange.Status.PENDING


def test_both_ids_refused(club, gm_connection):
    conn, _ = gm_connection
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(
            conn, [_item(), _shop([{"item_id": 1, "item_ref": "$ruby"}])], name="Both"
        )
    assert any("both item_id and item_ref" in m for m in exc.value.errors.values())


def test_forward_ref_refused(club, gm_connection):
    conn, _ = gm_connection
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(conn, [_shop([{"item_ref": "$ruby"}]), _item()], name="Forward")
    assert "Forward ref" in str(exc.value) or any(
        "Forward ref" in m for m in exc.value.errors.values()
    )


def test_stock_child_with_buy_list_refused(club, gm_connection):
    conn, _ = gm_connection
    stock = {
        "temp_id": "$stock",
        "kind": "shop_stock_update",
        "payload": {"shop_ref": "$shop", "lines": [], "buy_list": [{"tag": "Gem"}]},
    }
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(conn, [_shop([]), stock], name="Stock")
    assert any("cannot change a buy list" in m for m in exc.value.errors.values())

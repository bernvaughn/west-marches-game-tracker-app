"""Tests for shop_stock_update apply and undo, all through services.changes."""

import pytest

from agent_access.change_kinds import ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable
from agent_access.models import ProposedChange, TokenAuditLog
from agent_access.services.changes import approve, propose, reject, undo
from items.models import Item
from shops.models import Shop, ShopStock

DEFAULT_PAYLOAD = {
    "shop_id": 1,  # Will be replaced per test
    "lines": [
        {
            "action": "add",
            "item_id": 1,
            "bundle_units": 1,
            "quantity": 10,
            "sell_percent": 120,
            "buy_percent": 60,
        },
        {"action": "change", "stock_id": 1, "quantity": 5},
        {"action": "remove", "stock_id": 2},
    ],
}

_key_counter = iter(range(1, 1000))


def _next_key() -> str:
    return f"ssu-{next(_key_counter)}"


def _propose(conn, payload):
    return propose(conn, "shop_stock_update", payload, idempotency_key=_next_key())


def _approve(conn, club_admin, payload):
    """Propose then approve via services.changes; return (change, shop)."""
    change, _ = _propose(conn, payload)
    change = approve(change, club_admin)
    change.refresh_from_db()
    return change, change.target


def _audit_count(conn, action):
    return TokenAuditLog.objects.filter(connection=conn, action=action).count()


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def stacked_item(club):
    """A stacked item for testing bundle_units > 1."""
    return Item.objects.create(club=club, name="Parchment", is_stacked=True, unit_name="sheet")


@pytest.fixture
def item2(club):
    """A second item for testing multiple items."""
    return Item.objects.create(club=club, name="Rope 2", is_stacked=True, unit_name="coil")


@pytest.fixture
def shop_with_stock(gm_connection, club, item, item2):
    """Create a shop with some stock lines."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop", sell_percent=100, buy_percent=50)
    stock1 = ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=10)
    stock2 = ShopStock.objects.create(
        shop=shop,
        item=item2,
        bundle_units=2,
        quantity=5,
        sell_percent=150,
    )
    return shop, stock1, stock2


# =============================================================================
# Validation tests
# =============================================================================


@pytest.mark.django_db
def test_validate_requires_shop_id(gm_connection):
    conn, _ = gm_connection
    payload = {"lines": [{"action": "add", "item_id": 1}]}
    with pytest.raises(ChangeInvalid, match="shop_id is required"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_requires_lines(gm_connection):
    conn, _ = gm_connection
    payload = {"shop_id": 1}
    with pytest.raises(ChangeInvalid, match="lines is required"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_lines_max_50(gm_connection):
    conn, _ = gm_connection
    payload = {"shop_id": 1, "lines": [{"action": "add", "item_id": i} for i in range(51)]}
    with pytest.raises(ChangeInvalid, match="At most 50 lines allowed"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_unknown_item(gm_connection, club):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {"shop_id": shop.pk, "lines": [{"action": "add", "item_id": 9999}]}
    with pytest.raises(ChangeInvalid, match="Unknown item id 9999"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_retired_item(gm_connection, club):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    retired_item = Item.objects.create(club=club, name="Retired Item", retired=True)
    payload = {"shop_id": shop.pk, "lines": [{"action": "add", "item_id": retired_item.pk}]}
    with pytest.raises(ChangeInvalid, match="is retired"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_duplicate_add_in_shop(gm_connection, club, item):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    ShopStock.objects.create(shop=shop, item=item, bundle_units=1)
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "add", "item_id": item.pk, "bundle_units": 1}],
    }
    with pytest.raises(ChangeInvalid, match="already has a bundle"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_duplicate_add_in_proposal(gm_connection, club, item):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {
        "shop_id": shop.pk,
        "lines": [
            {"action": "add", "item_id": item.pk, "bundle_units": 1},
            {"action": "add", "item_id": item.pk, "bundle_units": 1},
        ],
    }
    with pytest.raises(ChangeInvalid, match="Duplicate add"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_nonexistent_stock_for_change(gm_connection, club):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {"shop_id": shop.pk, "lines": [{"action": "change", "stock_id": 9999, "quantity": 5}]}
    with pytest.raises(ChangeInvalid, match="Stock line 9999 does not exist"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_nonexistent_stock_for_remove(gm_connection, club):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {"shop_id": shop.pk, "lines": [{"action": "remove", "stock_id": 9999}]}
    with pytest.raises(ChangeInvalid, match="Stock line 9999 does not exist"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_change_requires_field(gm_connection, club, item):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(shop=shop, item=item, bundle_units=1)
    payload = {"shop_id": shop.pk, "lines": [{"action": "change", "stock_id": stock.pk}]}
    with pytest.raises(ChangeInvalid, match="requires at least one field to change"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_non_stacked_bundle_units(gm_connection, club):
    """Non-stacked items must have bundle_units=1."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    non_stacked = Item.objects.create(club=club, name="Sword", is_stacked=False)
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "add", "item_id": non_stacked.pk, "bundle_units": 2}],
    }
    with pytest.raises(ChangeInvalid, match="Non-stacked items must have bundle size 1"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_change_non_stacked_bundle_units(gm_connection, club):
    """Changing bundle_units on non-stacked item is refused."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    non_stacked = Item.objects.create(club=club, name="Sword", is_stacked=False)
    stock = ShopStock.objects.create(shop=shop, item=non_stacked, bundle_units=1)
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "change", "stock_id": stock.pk, "bundle_units": 2}],
    }
    with pytest.raises(ChangeInvalid, match="Non-stacked items must have bundle size 1"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_conflicting_change_and_remove(gm_connection, club, item):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(shop=shop, item=item, bundle_units=1)
    payload = {
        "shop_id": shop.pk,
        "lines": [
            {"action": "change", "stock_id": stock.pk, "quantity": 5},
            {"action": "remove", "stock_id": stock.pk},
        ],
    }
    with pytest.raises(ChangeInvalid, match="Cannot both change and remove"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_invalid_action(gm_connection, club):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {"shop_id": shop.pk, "lines": [{"action": "invalid", "item_id": 1}]}
    with pytest.raises(ChangeInvalid, match="invalid action"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_percent_bounds(gm_connection, club, item):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    for field in ("sell_percent", "buy_percent"):
        for bad_value in (-1, 1001):
            payload = {
                "shop_id": shop.pk,
                "lines": [{"action": "add", "item_id": item.pk, field: bad_value}],
            }
            with pytest.raises(ChangeInvalid, match=f"{field} must be between 0 and 1000"):
                _propose(conn, payload)


@pytest.mark.django_db
def test_validate_bundle_units_min(gm_connection, club, item):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "add", "item_id": item.pk, "bundle_units": 0}],
    }
    with pytest.raises(ChangeInvalid, match="bundle_units must be at least 1"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_quantity_negative(gm_connection, club, item):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {"shop_id": shop.pk, "lines": [{"action": "add", "item_id": item.pk, "quantity": -1}]}
    with pytest.raises(ChangeInvalid, match="quantity must be 0 or more"):
        _propose(conn, payload)


@pytest.mark.django_db
def test_validate_shop_not_in_club(gm_connection, club, other_club, item):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=other_club, name="Other Shop")
    payload = {"shop_id": shop.pk, "lines": [{"action": "add", "item_id": item.pk}]}
    with pytest.raises(ChangeInvalid, match="No shop with id"):
        _propose(conn, payload)


# =============================================================================
# Approve / apply tests
# =============================================================================


@pytest.mark.django_db
def test_approve_add_stock(club_admin, gm_connection, club, stacked_item):
    """Approve adds a new stock line."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop", sell_percent=100, buy_percent=50)
    payload = {
        "shop_id": shop.pk,
        "lines": [
            {
                "action": "add",
                "item_id": stacked_item.pk,
                "bundle_units": 1,
                "quantity": 10,
                "sell_percent": 120,
            }
        ],
    }
    change, target_shop = _approve(conn, club_admin, payload)

    assert change.status == ProposedChange.Status.APPROVED
    assert target_shop == shop
    assert change.target_id == shop.pk

    stock = ShopStock.objects.get(shop=shop, item=stacked_item, bundle_units=1)
    assert stock.quantity == 10
    assert stock.bundle_units == 1
    assert stock.sell_percent == 120
    assert stock.buy_percent is None  # Not specified, uses shop default

    # applied should have the stock line's fields
    assert str(stock.pk) in change.applied
    assert change.applied[str(stock.pk)]["quantity"] == 10
    assert change.applied[str(stock.pk)]["sell_percent"] == 120

    assert _audit_count(conn, TokenAuditLog.Action.APPROVE) == 1


@pytest.mark.django_db
def test_approve_change_stock(club_admin, gm_connection, club, item):
    """Approve changes an existing stock line."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop", sell_percent=100, buy_percent=50)
    stock = ShopStock.objects.create(
        shop=shop,
        item=item,
        bundle_units=1,
        quantity=10,
        sell_percent=120,
    )
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "change", "stock_id": stock.pk, "quantity": 5, "sell_percent": 150}],
    }
    change, _ = _approve(conn, club_admin, payload)

    stock.refresh_from_db()
    assert stock.quantity == 5
    assert stock.sell_percent == 150
    assert stock.bundle_units == 1  # Unchanged
    assert stock.buy_percent is None  # Unchanged

    assert str(stock.pk) in change.applied
    assert change.applied[str(stock.pk)]["quantity"] == 5
    assert change.applied[str(stock.pk)]["sell_percent"] == 150


@pytest.mark.django_db
def test_approve_remove_stock(club_admin, gm_connection, club, item):
    """Approve removes an existing stock line."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=10)
    stock_pk = stock.pk
    payload = {"shop_id": shop.pk, "lines": [{"action": "remove", "stock_id": stock_pk}]}
    change, _ = _approve(conn, club_admin, payload)

    assert not ShopStock.objects.filter(pk=stock_pk).exists()
    assert str(stock_pk) in change.applied
    # applied should have the before state for undo
    assert change.applied[str(stock_pk)]["quantity"] == 10


@pytest.mark.django_db
def test_approve_multiple_actions(club_admin, gm_connection, club, stacked_item, item2):
    """Approve handles add, change, remove in one proposal."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock1 = ShopStock.objects.create(shop=shop, item=stacked_item, bundle_units=1, quantity=10)
    stock2 = ShopStock.objects.create(shop=shop, item=item2, bundle_units=2, quantity=5)

    payload = {
        "shop_id": shop.pk,
        "lines": [
            {"action": "add", "item_id": stacked_item.pk, "bundle_units": 3, "quantity": 20},
            {"action": "change", "stock_id": stock1.pk, "quantity": 15},
            {"action": "remove", "stock_id": stock2.pk},
        ],
    }
    change, _ = _approve(conn, club_admin, payload)

    # Added line
    new_stock = ShopStock.objects.get(shop=shop, item=stacked_item, bundle_units=3)
    assert new_stock.quantity == 20

    # Changed line
    stock1.refresh_from_db()
    assert stock1.quantity == 15

    # Removed line
    assert not ShopStock.objects.filter(pk=stock2.pk).exists()

    assert _audit_count(conn, TokenAuditLog.Action.APPROVE) == 1


@pytest.mark.django_db
def test_approve_quantity_zero_means_unlimited(club_admin, gm_connection, club, stacked_item):
    """Quantity 0 or null means unlimited (None in DB)."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    # Test with quantity=0
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "add", "item_id": stacked_item.pk, "quantity": 0}],
    }
    change, _ = _approve(conn, club_admin, payload)
    stock = ShopStock.objects.get(shop=shop, item=stacked_item)
    assert stock.quantity is None


@pytest.mark.django_db
def test_approve_sell_percent_zero_means_shop_default(
    club_admin, gm_connection, club, stacked_item
):
    """sell_percent 0 means shop default (None in DB)."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop", sell_percent=120)
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "add", "item_id": stacked_item.pk, "sell_percent": 0}],
    }
    change, _ = _approve(conn, club_admin, payload)
    stock = ShopStock.objects.get(shop=shop, item=stacked_item)
    assert stock.sell_percent is None


@pytest.mark.django_db
def test_approve_atomic_all_or_nothing(club_admin, gm_connection, club, item):
    """If one line fails, none are applied - validation catches before approve."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=10)

    # Invalid change (nonexistent stock) - validation should catch this
    payload = {
        "shop_id": shop.pk,
        "lines": [
            {"action": "add", "item_id": item.pk, "bundle_units": 2, "quantity": 5},
            {"action": "change", "stock_id": 9999, "quantity": 5},
        ],
    }
    with pytest.raises(ChangeInvalid, match="Stock line 9999 does not exist"):
        _propose(conn, payload)

    # Neither line should be applied
    assert ShopStock.objects.filter(shop=shop, item=item, bundle_units=2).count() == 0
    assert ShopStock.objects.filter(shop=shop, item=item).count() == 1  # Only original


@pytest.mark.django_db
def test_approve_name_clash_on_add_after_proposal(club_admin, gm_connection, club, item):
    """Same item+bundle added by human before approve -> ChangeInvalid."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "add", "item_id": item.pk, "bundle_units": 1}],
    }
    change, _ = _propose(conn, payload)
    # Human adds the same item+bundle
    ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=5)

    with pytest.raises(ChangeInvalid, match="already has a bundle"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING


# =============================================================================
# Reject tests
# =============================================================================


@pytest.mark.django_db
def test_reject_creates_no_stock(club_admin, gm_connection, club, item):
    """Reject creates no stock changes."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {"shop_id": shop.pk, "lines": [{"action": "add", "item_id": item.pk, "quantity": 10}]}
    change, _ = _propose(conn, payload)
    change = reject(change, club_admin)
    change.refresh_from_db()

    assert change.status == ProposedChange.Status.REJECTED
    assert ShopStock.objects.filter(shop=shop).count() == 0
    assert _audit_count(conn, TokenAuditLog.Action.REJECT) == 1


# =============================================================================
# Undo tests
# =============================================================================


@pytest.mark.django_db
def test_undo_add_restores_to_absent(club_admin, gm_connection, club, stacked_item):
    """Undo of an add deletes the stock line."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "add", "item_id": stacked_item.pk, "quantity": 10}],
    }
    change, _ = _approve(conn, club_admin, payload)
    stock = ShopStock.objects.get(shop=shop, item=stacked_item)
    stock_pk = stock.pk

    undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert not ShopStock.objects.filter(pk=stock_pk).exists()
    assert _audit_count(conn, TokenAuditLog.Action.UNDO) == 1


@pytest.mark.django_db
def test_undo_change_restores_before(club_admin, gm_connection, club, item):
    """Undo of a change restores the before snapshot."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(
        shop=shop,
        item=item,
        bundle_units=1,
        quantity=10,
        sell_percent=120,
        buy_percent=60,
    )
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "change", "stock_id": stock.pk, "quantity": 5, "sell_percent": 150}],
    }
    change, _ = _approve(conn, club_admin, payload)

    undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    stock.refresh_from_db()
    assert stock.quantity == 10
    assert stock.sell_percent == 120
    assert stock.buy_percent == 60


@pytest.mark.django_db
def test_undo_remove_recreates_line(club_admin, gm_connection, club, item):
    """Undo of a remove recreates the stock line with before values."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(
        shop=shop,
        item=item,
        bundle_units=1,
        quantity=10,
        sell_percent=120,
        buy_percent=60,
    )
    stock_pk = stock.pk
    payload = {"shop_id": shop.pk, "lines": [{"action": "remove", "stock_id": stock_pk}]}
    change, _ = _approve(conn, club_admin, payload)

    undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    # Restored line has a new PK, find by item and bundle_units
    restored = ShopStock.objects.get(shop=shop, item=item, bundle_units=1)
    assert restored.quantity == 10
    assert restored.sell_percent == 120
    assert restored.buy_percent == 60
    assert restored.bundle_units == 1


@pytest.mark.django_db
def test_undo_refusal_edited_after_approval(club_admin, gm_connection, club, item):
    """Undo refuses if a line was edited after approval."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=10)
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "change", "stock_id": stock.pk, "quantity": 5}],
    }
    change, _ = _approve(conn, club_admin, payload)
    # Human edits the line after approval
    stock.quantity = 20
    stock.save()

    with pytest.raises(ChangeNotUndoable, match="was edited after approval"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    stock.refresh_from_db()
    assert stock.quantity == 20


@pytest.mark.django_db
def test_undo_refusal_added_line_deleted(club_admin, gm_connection, club, stacked_item):
    """Undo refuses if an added line was deleted after approval."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "add", "item_id": stacked_item.pk, "quantity": 10}],
    }
    change, _ = _approve(conn, club_admin, payload)
    stock = ShopStock.objects.get(shop=shop, item=stacked_item)
    stock.delete()

    with pytest.raises(ChangeNotUndoable, match="was deleted after approval"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


@pytest.mark.django_db
def test_undo_refusal_removed_line_recreated(club_admin, gm_connection, club, item):
    """Undo refuses if a removed line was recreated after approval."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=10)
    stock_pk = stock.pk
    payload = {"shop_id": shop.pk, "lines": [{"action": "remove", "stock_id": stock_pk}]}
    change, _ = _approve(conn, club_admin, payload)
    # Human recreates the line
    ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=5)

    with pytest.raises(ChangeNotUndoable, match="was recreated after approval"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


@pytest.mark.django_db
def test_undo_refusal_changed_line_deleted(club_admin, gm_connection, club, item):
    """Undo refuses if a changed line was deleted after approval."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=10)
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "change", "stock_id": stock.pk, "quantity": 5}],
    }
    change, _ = _approve(conn, club_admin, payload)
    stock.delete()

    with pytest.raises(ChangeNotUndoable, match="was deleted after approval"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


@pytest.mark.django_db
def test_undo_not_approved(club_admin, gm_connection, club, item):
    """Undo of pending/rejected raises ChangeNotApplicable."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    for status in (ProposedChange.Status.PENDING, ProposedChange.Status.REJECTED):
        change = ProposedChange.objects.create(
            club=club,
            connection=conn,
            kind="shop_stock_update",
            payload={"shop_id": shop.pk, "lines": [{"action": "add", "item_id": item.pk}]},
            status=status,
        )
        with pytest.raises(ChangeNotApplicable):
            undo(change, club_admin)


@pytest.mark.django_db
def test_undo_shop_gone(club_admin, gm_connection, club, item):
    """Undo of a deleted shop refuses."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {"shop_id": shop.pk, "lines": [{"action": "add", "item_id": item.pk}]}
    change, _ = _approve(conn, club_admin, payload)
    shop.delete()

    with pytest.raises(ChangeNotUndoable, match="shop no longer exists"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


# =============================================================================
# Diff tests
# =============================================================================


@pytest.mark.django_db
def test_diff_add(club_admin, gm_connection, club, stacked_item):
    """Diff shows add with before empty and after values."""
    from agent_access.change_kinds import get as get_kind

    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {
        "shop_id": shop.pk,
        "lines": [
            {
                "action": "add",
                "item_id": stacked_item.pk,
                "bundle_units": 2,
                "quantity": 10,
                "sell_percent": 120,
            }
        ],
    }
    change, _ = _propose(conn, payload)

    kind = get_kind("shop_stock_update")
    rows = kind.diff(change)

    assert len(rows) == 1
    assert rows[0].label == f"Add {stacked_item.name} (bundle 2)"
    assert rows[0].before == "—"
    assert "qty: 10" in rows[0].after
    assert "sell%: 120" in rows[0].after
    assert "buy%: shop default" in rows[0].after


@pytest.mark.django_db
def test_diff_change(club_admin, gm_connection, club, item):
    """Diff shows change with before and after."""
    from agent_access.change_kinds import get as get_kind

    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(
        shop=shop,
        item=item,
        bundle_units=1,
        quantity=10,
        sell_percent=120,
        buy_percent=60,
    )
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "change", "stock_id": stock.pk, "quantity": 5, "sell_percent": 150}],
    }
    change, _ = _propose(conn, payload)

    kind = get_kind("shop_stock_update")
    rows = kind.diff(change)

    assert len(rows) == 1
    assert rows[0].label == f"Change {item.name} (stock_id {stock.pk})"
    assert "qty: 10" in rows[0].before
    assert "bundle: 1" in rows[0].before
    assert "sell%: 120" in rows[0].before
    assert "buy%: 60" in rows[0].before
    assert "qty: 5" in rows[0].after
    assert "sell%: 150" in rows[0].after


@pytest.mark.django_db
def test_diff_remove(club_admin, gm_connection, club, item):
    """Diff shows remove with before values and after removed."""
    from agent_access.change_kinds import get as get_kind

    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(
        shop=shop,
        item=item,
        bundle_units=1,
        quantity=10,
        sell_percent=120,
    )
    payload = {"shop_id": shop.pk, "lines": [{"action": "remove", "stock_id": stock.pk}]}
    change, _ = _propose(conn, payload)

    kind = get_kind("shop_stock_update")
    rows = kind.diff(change)

    assert len(rows) == 1
    assert rows[0].label == f"Remove {item.name} (stock_id {stock.pk})"
    assert "qty: 10" in rows[0].before
    assert "sell%: 120" in rows[0].before
    assert rows[0].after == "— (removed)"


# =============================================================================
# Snapshot tests
# =============================================================================


@pytest.mark.django_db
def test_snapshot_includes_before_values(club_admin, gm_connection, club, item):
    """Snapshot stores before values for change/remove lines."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(
        shop=shop,
        item=item,
        bundle_units=1,
        quantity=10,
        sell_percent=120,
        buy_percent=60,
    )
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "change", "stock_id": stock.pk, "quantity": 5}],
    }
    change, _ = _propose(conn, payload)

    before = change.before
    assert str(stock.pk) in before
    assert before[str(stock.pk)]["quantity"] == 10
    assert before[str(stock.pk)]["sell_percent"] == 120
    assert before[str(stock.pk)]["buy_percent"] == 60


@pytest.mark.django_db
def test_snapshot_includes_add_proposed_values(club_admin, gm_connection, club, stacked_item):
    """Snapshot includes proposed values for add lines under synthetic keys."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "add", "item_id": stacked_item.pk, "bundle_units": 2, "quantity": 10}],
    }
    change, _ = _propose(conn, payload)

    before = change.before
    # Should have an add_1 key with proposed values
    add_keys = [k for k in before if k.startswith("add_")]
    assert len(add_keys) == 1
    add_info = before[add_keys[0]]
    assert add_info["action"] == "add"
    assert add_info["item_id"] == stacked_item.pk
    assert add_info["bundle_units"] == 2
    assert add_info["quantity"] == 10


# =============================================================================
# Stale check at approval time
# =============================================================================


@pytest.mark.django_db
def test_approve_stale_warning_on_change_line(club_admin, gm_connection, club, item):
    """Approve rejects a change line that was edited by human since proposal."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(
        shop=shop,
        item=item,
        bundle_units=1,
        quantity=10,
        sell_percent=120,
    )
    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "change", "stock_id": stock.pk, "quantity": 5}],
    }
    change, _ = _propose(conn, payload)
    # Human edits the line after proposal but before approval
    stock.quantity = 20
    stock.save()

    with pytest.raises(ChangeInvalid, match="changed after this proposal"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    stock.refresh_from_db()
    assert stock.quantity == 20  # Human's value preserved


# =============================================================================
# Idempotency tests
# =============================================================================


@pytest.mark.django_db
def test_propose_idempotency(gm_connection, club, item):
    """Same idempotency key returns existing proposal."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    payload = {"shop_id": shop.pk, "lines": [{"action": "add", "item_id": item.pk}]}
    key = "test-idempotency-key"
    change1, created1 = propose(conn, "shop_stock_update", payload, idempotency_key=key)
    change2, created2 = propose(conn, "shop_stock_update", payload, idempotency_key=key)

    assert created1 is True
    assert created2 is False
    assert change1.pk == change2.pk


# =============================================================================
# Transaction / atomicity tests
# =============================================================================


@pytest.mark.django_db
def test_apply_all_or_nothing_on_error(club_admin, gm_connection, club, stacked_item):
    """If any line fails during apply, all changes are rolled back."""
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    ShopStock.objects.create(shop=shop, item=stacked_item, bundle_units=1, quantity=10)

    # Valid add + retired item (validation should catch at propose time now)
    retired = Item.objects.create(club=club, name="Retired", retired=True)
    payload = {
        "shop_id": shop.pk,
        "lines": [
            {"action": "add", "item_id": stacked_item.pk, "bundle_units": 2, "quantity": 5},
            {"action": "add", "item_id": retired.pk, "quantity": 5},  # Retired item
        ],
    }
    with pytest.raises(ChangeInvalid, match="is retired"):
        _propose(conn, payload)

    # Neither add should have happened
    assert ShopStock.objects.filter(shop=shop).count() == 1  # Only original

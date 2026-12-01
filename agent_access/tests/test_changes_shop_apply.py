"""Tests for shop_create apply and undo (T4), all through services.changes."""

from itertools import count

import pytest
from django.contrib.contenttypes.models import ContentType

from agent_access.change_kinds import ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable
from agent_access.change_kinds.shop_create import undo as shop_undo
from agent_access.models import ProposedChange, TokenAuditLog
from agent_access.services.changes import approve, propose, reject, undo
from ledger.models import LedgerEntry
from shops.models import FavoriteShop, Rotation, Shop, ShopStock

DEFAULT_PAYLOAD = {
    "name": "The Wandering Cart",
    "description": "A dusty shop on the corner.",
    "keeper_name": "Old Man Willow",
    "keeper_description": "Grumpy but fair.",
    "color": "forest",
    "silhouette": "hooded_trader",
    "building": "general_store",
    "street_position": 3,
    "symbol": "☿",
    "sell_percent": 120,
    "buy_percent": 60,
}

_key_counter = count(1)


def _next_key() -> str:
    return f"sc-{next(_key_counter)}"


def _propose(conn, payload=None):
    return propose(
        conn, "shop_create", payload or dict(DEFAULT_PAYLOAD), idempotency_key=_next_key()
    )


def _approve_shop(club_admin, conn, payload=None):
    """Propose then approve via services.changes; return (change, shop)."""
    change, _ = _propose(conn, payload)
    change = approve(change, club_admin)
    change.refresh_from_db()
    return change, change.target


def _audit_count(conn, action):
    return TokenAuditLog.objects.filter(connection=conn, action=action).count()


# =============================================================================
# Approve / apply
# =============================================================================


@pytest.mark.django_db
def test_approve_creates_shop_with_all_fields(club_admin, gm_connection):
    """approve creates the Shop in the club, stores applied, and links target."""
    conn, _secret = gm_connection
    change, shop = _approve_shop(club_admin, conn)

    assert change.status == ProposedChange.Status.APPROVED
    assert change.approved_by == club_admin
    assert change.approved_at is not None

    assert isinstance(shop, Shop)
    assert shop.club == conn.club
    for field, value in DEFAULT_PAYLOAD.items():
        assert getattr(shop, field) == value, field

    assert change.applied == {field: getattr(shop, field) for field in DEFAULT_PAYLOAD}

    assert _audit_count(conn, TokenAuditLog.Action.APPROVE) == 1
    audit = TokenAuditLog.objects.get(
        connection=conn,
        action=TokenAuditLog.Action.APPROVE,
        metadata__proposed_change_id=change.pk,
    )
    assert audit.metadata["target"] == f"shops.shop:{shop.pk}"
    assert change.rejected_by is None and change.rejected_at is None
    assert change.reversed_by is None and change.reversed_at is None


@pytest.mark.django_db
def test_reject_creates_no_shop(club_admin, gm_connection):
    """reject creates no Shop; status rejected with who/when and a REJECT audit row."""
    conn, _secret = gm_connection
    change, _ = _propose(conn)
    change = reject(change, club_admin)
    change.refresh_from_db()

    assert change.status == ProposedChange.Status.REJECTED
    assert change.rejected_by == club_admin
    assert change.rejected_at is not None
    assert change.target_id is None
    assert not Shop.objects.filter(club=conn.club).exists()

    assert _audit_count(conn, TokenAuditLog.Action.REJECT) == 1


@pytest.mark.django_db
def test_pending_proposal_creates_no_shop(gm_connection):
    """A pending proposal writes nothing to shop tables."""
    conn, _secret = gm_connection
    _propose(conn)

    assert not Shop.objects.filter(club=conn.club).exists()


@pytest.mark.django_db
def test_apply_name_clash_after_proposal(club_admin, gm_connection, club):
    """A same-named shop created before approve -> ChangeInvalid, stays pending."""
    conn, _secret = gm_connection
    change, _ = _propose(conn)
    # A same-named shop appears after the proposal was accepted.
    Shop.objects.create(club=club, name="the wandering cart")

    with pytest.raises(ChangeInvalid, match="already exists"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert Shop.objects.filter(club=club).count() == 1
    assert _audit_count(conn, TokenAuditLog.Action.APPROVE) == 0


# =============================================================================
# Undo: happy path
# =============================================================================


@pytest.mark.django_db
def test_undo_untouched_shop(club_admin, gm_connection):
    """Undo deletes an untouched shop; reversed with who/when and a UNDO audit row."""
    conn, _secret = gm_connection
    change, shop = _approve_shop(club_admin, conn)
    shop_pk = shop.pk
    target = f"shops.shop:{shop_pk}"

    undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert change.reversed_by == club_admin
    assert change.reversed_at is not None
    # approved_by/at are kept
    assert change.approved_by == club_admin
    assert change.approved_at is not None
    assert not Shop.objects.filter(pk=shop_pk).exists()

    assert _audit_count(conn, TokenAuditLog.Action.UNDO) == 1
    audit = TokenAuditLog.objects.get(
        connection=conn,
        action=TokenAuditLog.Action.UNDO,
        metadata__proposed_change_id=change.pk,
    )
    assert audit.metadata["target"] == target


# =============================================================================
# Undo: refusals
# =============================================================================


def _edit_description(shop, club, character, item):
    shop.description = "Edited after approval."
    shop.save()


def _edit_sell_percent(shop, club, character, item):
    shop.sell_percent = 999
    shop.save()


def _add_stock(shop, club, character, item):
    ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=5)


def _add_to_rotation(shop, club, character, item):
    rotation = Rotation.objects.create(club=club, name="Summer rotation", open_date="2024-06-01")
    rotation.shops.add(shop)


def _add_favourite(shop, club, character, item):
    shop_ct = ContentType.objects.get_for_model(Shop)
    FavoriteShop.objects.create(character=character, content_type=shop_ct, object_id=shop.pk)


def _add_ledger_entry(shop, club, character, item):
    LedgerEntry.objects.create(club=club, character=character, kind="award", shop=shop)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "setup,message",
    [
        (_edit_description, "The shop was edited after it was created"),
        (_edit_sell_percent, "The shop was edited after it was created"),
        (_add_stock, "The shop has stock"),
        (_add_to_rotation, "The shop is in a rotation"),
        (_add_favourite, "The shop is a favourite"),
        (_add_ledger_entry, "The shop has ledger history"),
    ],
)
def test_undo_refusals(club_admin, gm_connection, club, character, item, setup, message):
    """Each refusal raises ChangeNotUndoable; shop stays, status approved, no audit."""
    conn, _secret = gm_connection
    change, shop = _approve_shop(club_admin, conn)
    shop_pk = shop.pk
    setup(shop, club, character, item)

    with pytest.raises(ChangeNotUndoable, match=message):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert change.reversed_by is None
    assert change.reversed_at is None
    assert Shop.objects.filter(pk=shop_pk).exists()
    assert _audit_count(conn, TokenAuditLog.Action.UNDO) == 0


@pytest.mark.django_db
def test_undo_shop_already_gone(club_admin, gm_connection):
    """Undo of a deleted shop refuses: 'The shop no longer exists', status stays approved."""
    conn, _secret = gm_connection
    change, shop = _approve_shop(club_admin, conn)
    shop.delete()

    with pytest.raises(ChangeNotUndoable, match="no longer exists"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert change.reversed_by is None
    assert change.reversed_at is None
    assert _audit_count(conn, TokenAuditLog.Action.UNDO) == 0


# =============================================================================
# Undo: not approved
# =============================================================================


@pytest.mark.django_db
@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_undo_not_approved(club_admin, gm_connection, make_change, status):
    """Undo of pending/rejected raises ChangeNotApplicable; changes nothing, no audit."""
    conn, _secret = gm_connection
    change = make_change(
        connection=conn, kind="shop_create", payload=dict(DEFAULT_PAYLOAD), status=status
    )

    with pytest.raises(ChangeNotApplicable):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == status
    assert change.reversed_by is None
    assert change.reversed_at is None
    assert _audit_count(conn, TokenAuditLog.Action.UNDO) == 0


@pytest.mark.django_db
def test_second_undo_of_reversed_change(club_admin, gm_connection):
    """Second undo of a reversed change raises ChangeNotApplicable; one UNDO audit row only."""
    conn, _secret = gm_connection
    change, _shop = _approve_shop(club_admin, conn)
    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED

    with pytest.raises(ChangeNotApplicable):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert _audit_count(conn, TokenAuditLog.Action.UNDO) == 1


@pytest.mark.django_db
def test_shop_create_undo_guard_on_pending_change(gm_connection):
    """Direct shop_create.undo on a pending change raises ChangeNotUndoable (guard)."""
    conn, _secret = gm_connection
    change, _ = _propose(conn)

    with pytest.raises(ChangeNotUndoable, match="Only approved changes can be undone"):
        shop_undo(change, conn.user)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING

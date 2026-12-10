"""Tests for the change_undo view (T6)."""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

from agent_access.models import ProposedChange, TokenAuditLog
from agent_access.services.changes import approve, propose
from ledger.models import LedgerEntry
from shops.models import FavoriteShop, Rotation, Shop, ShopStock
from tests.html_utils import strip_tokens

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

_key_counter = iter(range(1, 1000))


def _next_key():
    return f"sc-undo-{next(_key_counter)}"


def _propose(conn, payload=None):
    return propose(
        conn, "shop_create", payload or dict(DEFAULT_PAYLOAD), idempotency_key=_next_key()
    )


def _approve_shop(admin_user, conn, payload=None):
    """Propose then approve via services.changes; return (change, shop)."""
    change, _ = _propose(conn, payload)
    change = approve(change, admin_user)
    change.refresh_from_db()
    return change, change.target


# ---------------------------------------------------------------------------
# Undo view: success
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_undo_admin_ok(club_admin, club, login, gm_connection):
    """Club admin can undo an approved change; shop deleted, reversed status."""
    conn, _secret = gm_connection
    change, shop = _approve_shop(club_admin, conn)
    shop_pk = shop.pk

    client = login(club_admin)
    url = reverse("agent_access:change_undo", args=[club.slug, change.pk])
    response = client.post(url, follow=True)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Proposal undone." in content

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert change.reversed_by == club_admin
    assert change.reversed_at is not None
    assert not Shop.objects.filter(pk=shop_pk).exists()

    assert (
        TokenAuditLog.objects.filter(
            connection=change.connection, action=TokenAuditLog.Action.UNDO
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_undo_get_405(club_admin, club, login, gm_connection):
    """GET on undo returns 405."""
    conn, _secret = gm_connection
    change, _shop = _approve_shop(club_admin, conn)

    client = login(club_admin)
    url = reverse("agent_access:change_undo", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 405


@pytest.mark.django_db
def test_undo_gm_403(game_master, club, login, gm_connection, club_admin):
    """Game master gets 403 on undo."""
    conn, _secret = gm_connection
    change, _shop = _approve_shop(club_admin, conn)

    client = login(game_master)
    url = reverse("agent_access:change_undo", args=[club.slug, change.pk])
    response = client.post(url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_undo_player_403(player, club, login, gm_connection, club_admin):
    """Player gets 403 on undo."""
    conn, _secret = gm_connection
    change, _shop = _approve_shop(club_admin, conn)

    client = login(player)
    url = reverse("agent_access:change_undo", args=[club.slug, change.pk])
    response = client.post(url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_undo_other_club_404(club_admin, club, login, other_club, gm_connection):
    """Admin of club A gets 404 for undoing a change in club B."""
    conn, _secret = gm_connection
    change, _shop = _approve_shop(club_admin, conn)
    change.club = other_club
    change.save(update_fields=["club"])

    client = login(club_admin)
    url = reverse("agent_access:change_undo", args=[club.slug, change.pk])
    response = client.post(url)
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Undo view: refusal messages shown on detail page
# ---------------------------------------------------------------------------


def _edit_description(shop, club, character, item):
    shop.description = "Edited after approval."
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
        (_add_stock, "The shop has stock"),
        (_add_to_rotation, "The shop is in a rotation"),
        (_add_favourite, "The shop is a favourite"),
        (_add_ledger_entry, "The shop has ledger history"),
    ],
)
def test_undo_refusal_shown_on_detail(
    club_admin, club, login, gm_connection, character, item, setup, message
):
    """Each ChangeNotUndoable refusal shows as an error on the detail page."""
    conn, _secret = gm_connection
    change, shop = _approve_shop(club_admin, conn)
    setup(shop, club, character, item)

    client = login(club_admin)
    url = reverse("agent_access:change_undo", args=[club.slug, change.pk])
    response = client.post(url, follow=True)
    assert response.status_code == 200
    content = response.content.decode()
    assert message in content

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert Shop.objects.filter(pk=shop.pk).exists()
    assert (
        TokenAuditLog.objects.filter(
            connection=change.connection, action=TokenAuditLog.Action.UNDO
        ).count()
        == 0
    )


@pytest.mark.django_db
def test_undo_shop_gone_shown_on_detail(club_admin, club, login, gm_connection):
    """Undo of a deleted shop shows 'no longer exists' on the detail page."""
    conn, _secret = gm_connection
    change, shop = _approve_shop(club_admin, conn)
    shop.delete()

    client = login(club_admin)
    url = reverse("agent_access:change_undo", args=[club.slug, change.pk])
    response = client.post(url, follow=True)
    assert response.status_code == 200
    content = response.content.decode()
    assert "no longer exists" in content

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


@pytest.mark.django_db
def test_undo_not_approved_shown_on_detail(club_admin, club, login, gm_connection):
    """Undo of a pending change shows an info message on the detail page."""
    conn, _secret = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=dict(DEFAULT_PAYLOAD),
        status=ProposedChange.Status.PENDING,
    )

    client = login(club_admin)
    url = reverse("agent_access:change_undo", args=[club.slug, change.pk])
    response = client.post(url, follow=True)
    assert response.status_code == 200
    content = response.content.decode()
    assert "already pending" in content

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING


# ---------------------------------------------------------------------------
# Undo view: Undo button present in detail template
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_detail_undo_button_only_when_approved(club_admin, club, login, gm_connection):
    """Undo button appears only when status is approved."""
    conn, _secret = gm_connection

    # Pending: no Undo button
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=dict(DEFAULT_PAYLOAD),
        status=ProposedChange.Status.PENDING,
    )
    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    assert "Undo" not in strip_tokens(response.content)

    # Approved: Undo button present
    change, _shop = _approve_shop(club_admin, conn)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    assert b"Undo" in response.content

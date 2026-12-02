"""Tests for proposed change review views."""

import pytest
from django.test import Client
from django.urls import reverse

from agent_access.change_kinds import _KINDS
from agent_access.change_kinds.base import ChangeInvalid, ChangeKind, DiffRow
from agent_access.models import ProposedChange, TokenAuditLog


class FakeKind:
    """A fake change kind for view tests."""

    key = "fake"
    label = "Fake change"

    @staticmethod
    def validate(club, raw):
        return {"name": raw.get("name", "Fake")}

    @staticmethod
    def snapshot(club, cleaned):
        return {}

    @staticmethod
    def apply(change, actor):
        return change.club

    @staticmethod
    def undo(change, actor):
        pass

    @staticmethod
    def diff(change):
        return [
            DiffRow(label="Name", before="", after=change.payload.get("name", "")),
            DiffRow(label="Description", before="", after=change.payload.get("description", "")),
        ]


@pytest.fixture
def fake_kind(monkeypatch):
    monkeypatch.setitem(_KINDS, "fake", FakeKind)


@pytest.fixture
def make_fake_change(club_admin, club, gm_connection, fake_kind):
    """Create a pending fake change for club_admin's club."""

    def _make(status="pending", name="Test Shop", payload=None, **kw):
        if payload is None:
            payload = {"name": name, "description": ""}
        conn, _ = gm_connection
        return ProposedChange.objects.create(
            club=club,
            connection=conn,
            kind="fake",
            payload=payload,
            status=status,
            **kw,
        )

    return _make


# ---------------------------------------------------------------------------
# List view
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_list_admin_ok(club_admin, club, login, make_fake_change):
    """Club admin can list proposed changes."""
    make_fake_change()
    client = login(club_admin)
    url = reverse("agent_access:changes", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    assert b"Test Shop" in response.content


@pytest.mark.django_db
def test_list_status_filter(club_admin, club, login, make_fake_change):
    """?status= filter works; bad value falls back to pending."""
    make_fake_change(status="approved", name="Approved Shop")
    client = login(club_admin)
    url = reverse("agent_access:changes", args=[club.slug])
    response = client.get(url, {"status": "approved"})
    assert response.status_code == 200
    assert b"Approved Shop" in response.content

    # Bad filter falls back to pending
    response = client.get(url, {"status": "bogus"})
    assert response.status_code == 200


@pytest.mark.django_db
def test_list_gm_403(game_master, club, login, make_fake_change):
    """Game master gets 403 on the list page."""
    make_fake_change()
    client = login(game_master)
    url = reverse("agent_access:changes", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_list_player_403(player, club, login, make_fake_change):
    """Player gets 403 on the list page."""
    make_fake_change()
    client = login(player)
    url = reverse("agent_access:changes", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_list_anonymous_redirects(club, login, make_fake_change):
    """Anonymous user is redirected to login."""
    make_fake_change()
    client = Client()
    url = reverse("agent_access:changes", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 302


# ---------------------------------------------------------------------------
# Detail view
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_detail_admin_ok(club_admin, club, login, make_fake_change):
    """Club admin can view a change's detail page."""
    change = make_fake_change()
    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    assert b"Name" in response.content
    assert b"Test Shop" in response.content
    assert b"Description" in response.content


@pytest.mark.django_db
def test_detail_unknown_kind_shows_payload(club_admin, club, login, make_fake_change):
    """Unknown kind shows raw payload in a <pre> block."""
    conn, _ = __import__("agent_access.tokens", fromlist=["create_token"]).create_token(
        club_admin, club, "Test agent"
    )
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="unknown_kind",
        payload={"name": "Hidden Shop"},
        status="pending",
    )
    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    assert b"Hidden Shop" in response.content
    assert b"<pre>" in response.content


@pytest.mark.django_db
def test_detail_gm_403(game_master, club, login, make_fake_change):
    """Game master gets 403 on the detail page."""
    change = make_fake_change()
    client = login(game_master)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_detail_player_403(player, club, login, make_fake_change):
    """Player gets 403 on the detail page."""
    change = make_fake_change()
    client = login(player)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_detail_other_club_404(club_admin, club, login, other_club, gm_connection):
    """Admin of club A gets 404 for a change in club B."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=other_club,
        connection=conn,
        kind="fake",
        payload={"name": "Other Shop"},
        status="pending",
    )
    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Approve view
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_approve_admin_ok(club_admin, club, login, make_fake_change):
    """Admin can approve a pending change."""
    change = make_fake_change()
    client = login(club_admin)
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    response = client.post(url)
    assert response.status_code == 302
    change.refresh_from_db()
    assert change.status == "approved"
    assert change.approved_by == club_admin
    assert change.approved_at is not None
    assert (
        TokenAuditLog.objects.filter(
            connection=change.connection, action=TokenAuditLog.Action.APPROVE
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_approve_get_405(club_admin, club, login, make_fake_change):
    """GET on approve returns 405."""
    change = make_fake_change()
    client = login(club_admin)
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 405


@pytest.mark.django_db
def test_approve_gm_403(game_master, club, login, make_fake_change):
    """Game master gets 403 on approve."""
    change = make_fake_change()
    client = login(game_master)
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    response = client.post(url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_approve_player_403(player, club, login, make_fake_change):
    """Player gets 403 on approve."""
    change = make_fake_change()
    client = login(player)
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    response = client.post(url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_approve_other_club_404(club_admin, club, login, other_club, gm_connection):
    """Admin of club A gets 404 for approving a change in club B."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=other_club,
        connection=conn,
        kind="fake",
        payload={"name": "Other Shop"},
        status="pending",
    )
    client = login(club_admin)
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    response = client.post(url)
    assert response.status_code == 404


@pytest.mark.django_db
def test_double_approve_info_message(club_admin, club, login, make_fake_change):
    """Second approve of a decided change shows info, no second audit row."""
    change = make_fake_change()
    client = login(club_admin)

    # First approve
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    client.post(url)
    change.refresh_from_db()
    assert change.status == "approved"
    approve_count = TokenAuditLog.objects.filter(
        connection=change.connection, action=TokenAuditLog.Action.APPROVE
    ).count()
    assert approve_count == 1

    # Second approve
    response = client.post(url)
    assert response.status_code == 302
    # Follow redirect to check the info message
    response = client.post(url, follow=True)
    content = response.content.decode()
    assert "already approved" in content
    change.refresh_from_db()
    assert change.status == "approved"
    approve_count = TokenAuditLog.objects.filter(
        connection=change.connection, action=TokenAuditLog.Action.APPROVE
    ).count()
    assert approve_count == 1


@pytest.mark.django_db
def test_approve_decided_rejected(club_admin, club, login, make_fake_change):
    """Approving an already-rejected change shows info, status unchanged."""
    change = make_fake_change(status="rejected")
    client = login(club_admin)
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    response = client.post(url, follow=True)
    content = response.content.decode()
    assert "already rejected" in content
    change.refresh_from_db()
    assert change.status == "rejected"


@pytest.mark.django_db
def test_approve_apply_error(club_admin, club, login, make_fake_change, monkeypatch):
    """Apply raising ChangeInvalid shows error message, status stays pending."""
    change = make_fake_change()

    def bad_apply(change, actor):
        raise ChangeInvalid("Cannot apply: shop name taken")

    fake = ChangeKind(
        key="bad_apply",
        label="BadApply",
        validate=lambda c, r: {"name": "Bad"},
        snapshot=lambda c, d: {},
        apply=bad_apply,
        undo=lambda c, a: None,
        diff=lambda c: [DiffRow(label="Name", before="", after="Bad")],
    )
    monkeypatch.setitem(_KINDS, "bad_apply", fake)

    change.kind = "bad_apply"
    change.save()

    client = login(club_admin)
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    response = client.post(url, follow=True)
    content = response.content.decode()
    assert "Cannot apply" in content
    change.refresh_from_db()
    assert change.status == "pending"


# ---------------------------------------------------------------------------
# Reject view
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_reject_admin_ok(club_admin, club, login, make_fake_change):
    """Admin can reject a pending change."""
    change = make_fake_change()
    client = login(club_admin)
    url = reverse("agent_access:change_reject", args=[club.slug, change.pk])
    response = client.post(url)
    assert response.status_code == 302
    change.refresh_from_db()
    assert change.status == "rejected"
    assert change.rejected_by == club_admin
    assert change.rejected_at is not None
    assert (
        TokenAuditLog.objects.filter(
            connection=change.connection, action=TokenAuditLog.Action.REJECT
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_reject_get_405(club_admin, club, login, make_fake_change):
    """GET on reject returns 405."""
    change = make_fake_change()
    client = login(club_admin)
    url = reverse("agent_access:change_reject", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 405


@pytest.mark.django_db
def test_reject_gm_403(game_master, club, login, make_fake_change):
    """Game master gets 403 on reject."""
    change = make_fake_change()
    client = login(game_master)
    url = reverse("agent_access:change_reject", args=[club.slug, change.pk])
    response = client.post(url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_reject_player_403(player, club, login, make_fake_change):
    """Player gets 403 on reject."""
    change = make_fake_change()
    client = login(player)
    url = reverse("agent_access:change_reject", args=[club.slug, change.pk])
    response = client.post(url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_reject_other_club_404(club_admin, club, login, other_club, gm_connection):
    """Admin of club A gets 404 for rejecting a change in club B."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=other_club,
        connection=conn,
        kind="fake",
        payload={"name": "Other Shop"},
        status="pending",
    )
    client = login(club_admin)
    url = reverse("agent_access:change_reject", args=[club.slug, change.pk])
    response = client.post(url)
    assert response.status_code == 404


@pytest.mark.django_db
def test_double_reject_info_message(club_admin, club, login, make_fake_change):
    """Second reject of a decided change shows info, no second audit row."""
    change = make_fake_change(status="rejected")
    client = login(club_admin)
    url = reverse("agent_access:change_reject", args=[club.slug, change.pk])
    response = client.post(url, follow=True)
    content = response.content.decode()
    assert "already rejected" in content
    change.refresh_from_db()
    assert change.status == "rejected"
    reject_count = TokenAuditLog.objects.filter(
        connection=change.connection, action=TokenAuditLog.Action.REJECT
    ).count()
    assert reject_count == 0  # No audit row: change was created already-rejected


# ---------------------------------------------------------------------------
# Approvals dropdown provider
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_pending_changes_provider_admin(club_admin, club, rf, make_fake_change):
    """Club admin sees pending changes in the dropdown provider."""
    from agent_access.approvals import pending_changes

    make_fake_change()
    make_fake_change(status="approved")  # Should not be counted
    request = rf.get("/")
    request.user = club_admin
    request.club = club
    request.membership = club_admin.memberships.filter(club=club).first()
    result = pending_changes(request)
    assert result is not None
    label, count, url = result
    assert label == "Proposed changes"
    assert count == 1
    assert url == reverse("agent_access:changes", args=[club.slug])


@pytest.mark.django_db
def test_pending_changes_provider_other_club(club_admin, club, other_club, rf, make_fake_change):
    """Provider count ignores other-club rows."""
    from agent_access.approvals import pending_changes

    make_fake_change()  # In club A
    # Create a change in club B
    from agent_access.tokens import create_token

    conn_b, _ = create_token(club_admin, other_club, "Agent B")
    ProposedChange.objects.create(
        club=other_club,
        connection=conn_b,
        kind="fake",
        payload={"name": "Other Shop"},
        status="pending",
    )
    request = rf.get("/")
    request.user = club_admin
    request.club = club
    request.membership = club_admin.memberships.filter(club=club).first()
    result = pending_changes(request)
    assert result is not None
    label, count, url = result
    assert count == 1  # Only club A's pending change


@pytest.mark.django_db
def test_pending_changes_provider_gm_none(game_master, club, rf):
    """Game master who is not an admin gets None."""
    from agent_access.approvals import pending_changes

    request = rf.get("/")
    request.user = game_master
    request.club = club
    request.membership = game_master.memberships.filter(club=club).first()
    result = pending_changes(request)
    assert result is None


@pytest.mark.django_db
def test_pending_changes_provider_player_none(player, club, rf):
    """Player gets None."""
    from agent_access.approvals import pending_changes

    request = rf.get("/")
    request.user = player
    request.club = club
    request.membership = player.memberships.filter(club=club).first()
    result = pending_changes(request)
    assert result is None


@pytest.mark.django_db
def test_pending_changes_provider_registered():
    """The provider is registered in approvals._providers."""
    from accounts import approvals
    from agent_access.approvals import pending_changes

    assert pending_changes in approvals._providers


# ---------------------------------------------------------------------------
# Undo marker in detail template
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_detail_undo_button_only_when_approved(club_admin, club, login, make_fake_change):
    """Undo button appears only when status is approved."""
    # Pending: no Undo button
    change = make_fake_change(status="pending")
    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    assert b"Undo" not in response.content

    # Approved: Undo button present
    change = make_fake_change(status="approved")
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    assert b"Undo" in response.content


# =============================================================================
# shop_stock_update change kind view tests
# =============================================================================


@pytest.fixture
def stacked_item(club):
    """A stacked item for testing bundle_units > 1."""
    from items.models import Item
    return Item.objects.create(club=club, name="Parchment", is_stacked=True, unit_name="sheet")


@pytest.fixture
def make_stock_change(club_admin, club, gm_connection, item, stacked_item):
    """Create a pending shop_stock_update change with proper before snapshot."""
    from agent_access.change_kinds.shop_stock_update import snapshot

    def _make(status="pending", lines=None, **kw):
        if lines is None:
            lines = [{"action": "add", "item_id": stacked_item.pk, "bundle_units": 1, "quantity": 10}]
        conn, _ = gm_connection
        shop = Shop.objects.create(club=club, name="Test Shop")
        payload = {"shop_id": shop.pk, "lines": lines}
        # Create the change with proper validation and snapshot
        from agent_access.services.changes import propose
        try:
            change, _ = propose(conn, "shop_stock_update", payload)
        except Exception:
            # For change/remove actions, the stock must exist first
            # Create a basic change manually with snapshot
            from agent_access.models import ProposedChange
            # Validate and snapshot manually
            from agent_access.change_kinds import get as get_kind
            kind = get_kind("shop_stock_update")
            cleaned = kind.validate(club, payload)
            before = kind.snapshot(club, cleaned)
            change = ProposedChange.objects.create(
                club=club,
                connection=conn,
                kind="shop_stock_update",
                payload=cleaned,
                before=before,
                status=status,
                **kw,
            )
        if status != "pending":
            change.status = status
            change.save(update_fields=["status"])
        return change

    return _make


@pytest.mark.django_db
def test_detail_shop_stock_update_shows_diff(club_admin, club, login, make_stock_change, stacked_item):
    """Detail view shows before/after diff for shop_stock_update."""
    change = make_stock_change()
    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "shop_stock_update" in content
    assert stacked_item.name in content
    assert "Add" in content
    assert "bundle 1" in content
    assert "qty: 10" in content


@pytest.mark.django_db
def test_detail_shop_stock_update_change_shows_before_after(club_admin, club, login, make_stock_change, item, gm_connection):
    """Detail view shows before/after for change action."""
    from shops.models import ShopStock
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=10, sell_percent=120)
    change = make_stock_change(lines=[{"action": "change", "stock_id": stock.pk, "quantity": 5, "sell_percent": 150}])
    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Change" in content
    assert "qty: 10" in content  # before
    assert "sell%: 120" in content  # before
    assert "qty: 5" in content  # after
    assert "sell%: 150" in content  # after


@pytest.mark.django_db
def test_detail_shop_stock_update_remove_shows_before(club_admin, club, login, make_stock_change, item, gm_connection):
    """Detail view shows before values for remove action."""
    from shops.models import ShopStock
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=10, sell_percent=120)
    change = make_stock_change(lines=[{"action": "remove", "stock_id": stock.pk}])
    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Remove" in content
    assert "qty: 10" in content
    assert "sell%: 120" in content
    assert "— (removed)" in content


@pytest.mark.django_db
def test_approve_shop_stock_update(club_admin, club, login, make_stock_change, stacked_item):
    """Admin can approve a shop_stock_update change."""
    change = make_stock_change()
    client = login(club_admin)
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    response = client.post(url, follow=True)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Proposal approved" in content
    change.refresh_from_db()
    assert change.status == "approved"
    assert change.approved_by == club_admin
    # Stock line should be created
    from shops.models import ShopStock
    stock = ShopStock.objects.get(shop__club=club, item=stacked_item, bundle_units=1)
    assert stock.quantity == 10


@pytest.mark.django_db
def test_reject_shop_stock_update(club_admin, club, login, make_stock_change):
    """Admin can reject a shop_stock_update change."""
    change = make_stock_change()
    client = login(club_admin)
    url = reverse("agent_access:change_reject", args=[club.slug, change.pk])
    response = client.post(url, follow=True)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Proposal rejected" in content
    change.refresh_from_db()
    assert change.status == "rejected"
    # No stock line created
    from shops.models import ShopStock
    assert ShopStock.objects.filter(shop__club=club).count() == 0


@pytest.mark.django_db
def test_undo_shop_stock_update(club_admin, club, login, make_stock_change, stacked_item):
    """Admin can undo an approved shop_stock_update change."""
    # First approve
    change = make_stock_change()
    from agent_access.services.changes import approve
    change = approve(change, club_admin)
    # Now undo via view
    client = login(club_admin)
    url = reverse("agent_access:change_undo", args=[club.slug, change.pk])
    response = client.post(url, follow=True)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Proposal undone" in content
    change.refresh_from_db()
    assert change.status == "reversed"
    # Stock line should be deleted
    from shops.models import ShopStock
    assert ShopStock.objects.filter(shop__club=club, item=stacked_item, bundle_units=1).count() == 0


@pytest.mark.django_db
def test_list_includes_shop_stock_update(club_admin, club, login, make_stock_change):
    """List view includes shop_stock_update changes."""
    make_stock_change()
    client = login(club_admin)
    url = reverse("agent_access:changes", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "shop_stock_update" in content
    assert "Test Shop" in content


# Need to import Shop for the fixture
from shops.models import Shop
from items.models import Item
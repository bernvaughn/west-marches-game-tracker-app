"""Tests for update_pending_proposal service and MCP tool."""

import pytest

from agent_access.models import ProposedChange, TokenAuditLog
from agent_access.services.pending_update import PendingUpdateError, update_pending

pytestmark = [pytest.mark.django_db]

H = {"HTTP_HOST": "testserver"}


# Full shop payload with all defaults (what validate returns)
FULL_SHOP_PAYLOAD = {
    "name": "Shop 1",
    "description": "A shop",
    "keeper_name": "",
    "keeper_description": "",
    "color": "parchment",
    "silhouette": "hooded_trader",
    "building": "general_store",
    "street_position": 0,
    "symbol": "",
    "sell_percent": 100,
    "buy_percent": 50,
}


@pytest.fixture
def call(mcp_raw):
    def _call(secret, tool, **arguments):
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
        result = mcp_raw(secret, body, headers=H).json()["result"]
        return result.get("isError", False), result

    return _call


# --- Service layer tests ---


def test_update_pending_owner_updates_pending(gm_connection, club):
    """Owner updates a pending proposal: payload and before rewritten,
    revision 0 -> 1, changed_at set, status still pending."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        before={},
        status=ProposedChange.Status.PENDING,
        revision=0,
    )

    new_payload = FULL_SHOP_PAYLOAD.copy()
    new_payload["name"] = "Updated Shop"
    new_payload["description"] = "Updated description"
    updated_change, changed = update_pending(conn, change.pk, new_payload)

    assert changed is True
    assert updated_change.payload == new_payload
    assert updated_change.before == {}  # snapshot for create is empty
    assert updated_change.revision == 1
    assert updated_change.changed_at is not None
    assert updated_change.status == ProposedChange.Status.PENDING
    assert updated_change.note == ""


def test_update_pending_second_change_increments_revision(gm_connection, club):
    """A second change gives revision 2."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        before={},
        status=ProposedChange.Status.PENDING,
        revision=0,
    )

    update_pending(conn, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"})
    change.refresh_from_db()
    assert change.revision == 1

    update_pending(conn, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated Again"})
    change.refresh_from_db()
    assert change.revision == 2


def test_update_pending_queue_position_kept(gm_connection, club):
    """Three pending changes; update the oldest; created/id unchanged and list order identical."""
    conn, secret = gm_connection

    change1 = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.PENDING,
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={**FULL_SHOP_PAYLOAD, "name": "Shop 2"},
        status=ProposedChange.Status.PENDING,
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={**FULL_SHOP_PAYLOAD, "name": "Shop 3"},
        status=ProposedChange.Status.PENDING,
    )

    initial_order = list(
        ProposedChange.objects.for_club(club)
        .filter(connection=conn, status=ProposedChange.Status.PENDING)
        .order_by("-created", "-id")
        .values_list("pk", flat=True)
    )

    update_pending(conn, change1.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"})

    final_order = list(
        ProposedChange.objects.for_club(club)
        .filter(connection=conn, status=ProposedChange.Status.PENDING)
        .order_by("-created", "-id")
        .values_list("pk", flat=True)
    )

    assert initial_order == final_order
    change1.refresh_from_db()
    assert change1.created is not None


def test_update_pending_other_connection_same_user_refused(gm_connection, club, game_master):
    """Another connection of the SAME user is refused."""
    from agent_access.tokens import create_token

    conn2, _ = create_token(game_master, club, "Second agent")

    conn1, secret1 = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn1,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.PENDING,
    )

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn2, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"})

    assert f"No proposal with id {change.pk} from this connection." in exc.value.message


def test_update_pending_other_club_refused(gm_connection, other_club_gm_connection, other_club):
    """A connection in another club is refused with the same message as not found."""
    conn1, secret1 = gm_connection
    conn2, secret2 = other_club_gm_connection

    change = ProposedChange.objects.create(
        club=conn1.club,
        connection=conn1,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.PENDING,
    )

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn2, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"})

    assert f"No proposal with id {change.pk} from this connection." in exc.value.message


@pytest.mark.parametrize("status", ["approved", "rejected", "reversed"])
def test_update_pending_decided_refused(gm_connection, club, status):
    """Decided proposals (approved, rejected, reversed) are refused and nothing written."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=status,
        revision=0,
    )
    original_payload = change.payload
    original_revision = change.revision

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"})

    assert f"Proposal {change.pk} is {status} and can no longer be changed." in exc.value.message
    change.refresh_from_db()
    assert change.payload == original_payload
    assert change.revision == original_revision


def test_update_pending_invalid_payload_errors_returned(gm_connection, club):
    """Invalid payload: all validate errors returned; row, revision and audit unchanged."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        before={},
        status=ProposedChange.Status.PENDING,
        revision=0,
    )
    original_payload = change.payload
    original_revision = change.revision

    # Invalid payload - empty name
    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn, change.pk, {**FULL_SHOP_PAYLOAD, "name": ""})

    assert exc.value.errors
    change.refresh_from_db()
    assert change.payload == original_payload
    assert change.revision == original_revision
    assert not TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=change.pk,
    ).exists()


def test_update_pending_unknown_keys_and_kind_cannot_change(gm_connection, club):
    """Unknown keys are rejected; the kind cannot change (payload validated against stored kind)."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        before={},
        status=ProposedChange.Status.PENDING,
    )

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn, change.pk, {**FULL_SHOP_PAYLOAD, "unknown_field": "value"})

    assert "unknown_field" in str(exc.value).lower() or "extra" in str(exc.value).lower()

    with pytest.raises(PendingUpdateError):
        update_pending(conn, change.pk, {"action_id": 1})


def test_update_pending_same_payload_noop(gm_connection, club):
    """Same payload again: changed: false, revision unchanged, no new audit row."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        before={},
        status=ProposedChange.Status.PENDING,
        revision=0,
    )

    updated_change, changed = update_pending(conn, change.pk, FULL_SHOP_PAYLOAD.copy())

    assert changed is False
    assert updated_change.revision == 0
    assert updated_change.changed_at is None
    assert not TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=change.pk,
    ).exists()


def test_update_pending_admin_edited_refused(gm_connection, club):
    """Admin-edited row (edited_payload set) is refused."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        before={},
        status=ProposedChange.Status.PENDING,
        edited_payload={**FULL_SHOP_PAYLOAD, "name": "Shop 1 Admin Edit"},
    )

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"})

    assert "An admin has already edited this proposal; send a new one." in exc.value.message


def test_update_pending_child_refused(gm_connection, club):
    """Child row (part of a bundle) is refused."""
    conn, secret = gm_connection

    parent = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.PENDING,
    )

    child = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_stock_update",
        payload={"shop_id": 1, "lines": []},
        status=ProposedChange.Status.PENDING,
        parent=parent,
    )

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn, child.pk, {"shop_id": 1, "lines": [{"action": "add", "item_id": 1}]})

    expected_msg = f"Proposal {child.pk} is part of bundle {parent.pk}; change the bundle."
    assert expected_msg in exc.value.message


def test_update_pending_bundle_with_children_refused(gm_connection, club):
    """Bundle row with children is refused."""
    conn, secret = gm_connection

    parent = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.PENDING,
    )

    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_stock_update",
        payload={"shop_id": 1, "lines": []},
        status=ProposedChange.Status.PENDING,
        parent=parent,
    )

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn, parent.pk, {**FULL_SHOP_PAYLOAD, "name": "Bundle Parent Updated"})

    assert "Bundles cannot be changed yet." in exc.value.message


def test_update_pending_audit_written(gm_connection, club):
    """
    Audit: exactly one change row per real update, with revision and
    changed field names in metadata.
    """
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={**FULL_SHOP_PAYLOAD, "name": "Shop 1", "description": "Original"},
        before={},
        status=ProposedChange.Status.PENDING,
        revision=0,
    )

    update_pending(
        conn,
        change.pk,
        {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated", "description": "Original"},
    )

    audit = TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=change.pk,
    ).first()

    assert audit is not None
    assert audit.user == conn.user
    assert audit.club == club
    assert audit.metadata["proposed_change_id"] == change.pk
    assert audit.metadata["kind"] == "shop_create"
    assert audit.metadata["revision"] == 1
    assert "name" in audit.metadata["changed_fields"]
    assert "description" not in audit.metadata["changed_fields"]


def test_update_pending_pending_cap_untouched(gm_connection, club):
    """Pending cap is untouched by an update (count of pending stays equal)."""
    conn, secret = gm_connection

    for i in range(3):
        ProposedChange.objects.create(
            club=club,
            connection=conn,
            kind="shop_create",
            payload={**FULL_SHOP_PAYLOAD, "name": f"Shop {i}"},
            status=ProposedChange.Status.PENDING,
        )

    initial_count = (
        ProposedChange.objects.for_club(club)
        .filter(connection=conn, status=ProposedChange.Status.PENDING)
        .count()
    )

    change = ProposedChange.objects.for_club(club).filter(connection=conn).first()
    update_pending(conn, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Updated Shop"})

    final_count = (
        ProposedChange.objects.for_club(club)
        .filter(connection=conn, status=ProposedChange.Status.PENDING)
        .count()
    )

    assert initial_count == final_count


# --- MCP end-to-end tests ---


def test_update_pending_mcp_end_to_end(call, mcp_raw, gm_connection, club):
    """MCP end-to-end through /mcp with tools/call (tool is listed; isError on refusal)."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.PENDING,
    )

    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    result = mcp_raw(secret, body, headers=H).json()["result"]
    tool_names = [t["name"] for t in result["tools"]]
    assert "update_pending_proposal" in tool_names

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=change.pk,
        payload={**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"},
    )
    assert not err
    data = res["structuredContent"]
    assert data["proposed_change_id"] == change.pk
    assert data["payload"]["name"] == "Shop 1 Updated"
    assert data["revision"] == 1
    assert data["changed"] is True
    assert data["changed_at"] is not None


def test_update_pending_mcp_refusal_not_found(call, gm_connection):
    """MCP tool returns isError when proposal not found."""
    _, secret = gm_connection

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=9999,
        payload={"name": "Shop"},
    )
    assert err
    assert "No proposal with id 9999 from this connection." in res["content"][0]["text"]


def test_update_pending_mcp_refusal_not_pending(call, gm_connection, club):
    """MCP tool returns isError when proposal is approved."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.APPROVED,
    )

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=change.pk,
        payload={**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"},
    )
    assert err
    expected = f"Proposal {change.pk} is approved and can no longer be changed."
    assert expected in res["content"][0]["text"]


def test_update_pending_mcp_invalid_payload(call, gm_connection, club):
    """MCP tool returns validation errors for invalid payload."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.PENDING,
    )

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=change.pk,
        payload={**FULL_SHOP_PAYLOAD, "name": ""},
    )
    assert err
    assert "name" in res["content"][0]["text"].lower()


def test_update_pending_mcp_note_too_long(call, gm_connection, club):
    """MCP tool refuses note longer than MAX_NOTE."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.PENDING,
    )

    long_note = "x" * 2001
    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=change.pk,
        payload=FULL_SHOP_PAYLOAD.copy(),
        note=long_note,
    )
    assert err
    assert "note must be at most 2000" in res["content"][0]["text"].lower()


def test_update_pending_mcp_same_payload_noop(call, gm_connection, club):
    """MCP tool returns changed: false for identical payload."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.PENDING,
    )

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=change.pk,
        payload=FULL_SHOP_PAYLOAD.copy(),
    )
    assert not err
    data = res["structuredContent"]
    assert data["changed"] is False
    assert data["revision"] == 0


def test_update_pending_mcp_admin_edited_refused(call, gm_connection, club):
    """MCP tool refuses admin-edited proposal."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.PENDING,
        edited_payload={**FULL_SHOP_PAYLOAD, "name": "Admin Edit"},
    )

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=change.pk,
        payload={**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"},
    )
    assert err
    assert "An admin has already edited this proposal; send a new one." in res["content"][0]["text"]


def test_update_pending_mcp_bundle_child_refused(call, gm_connection, club):
    """MCP tool refuses bundle child."""
    conn, secret = gm_connection

    parent = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.PENDING,
    )
    child = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_stock_update",
        payload={"shop_id": 1, "lines": []},
        status=ProposedChange.Status.PENDING,
        parent=parent,
    )

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=child.pk,
        payload={"shop_id": 1, "lines": []},
    )
    assert err
    expected = f"Proposal {child.pk} is part of bundle {parent.pk}; change the bundle."
    assert expected in res["content"][0]["text"]


def test_update_pending_mcp_bundle_parent_refused(call, gm_connection, club):
    """MCP tool refuses bundle parent with children."""
    conn, secret = gm_connection

    parent = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.PENDING,
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_stock_update",
        payload={"shop_id": 1, "lines": []},
        status=ProposedChange.Status.PENDING,
        parent=parent,
    )

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={**FULL_SHOP_PAYLOAD, "name": "Bundle Parent Updated"},
    )
    assert err
    assert "Bundles cannot be changed yet." in res["content"][0]["text"]


# --- Helper to use mcp_raw fixture in tests ---
@pytest.fixture
def mcp_raw():
    """Raw MCP call for testing tool registration."""
    import json

    from django.test import Client

    MCP_HEADERS = {
        "HTTP_ACCEPT": "application/json, text/event-stream",
        "HTTP_MCP_PROTOCOL_VERSION": "2025-11-25",
    }

    def call(secret, body, headers=None):
        extra = dict(MCP_HEADERS)
        if secret is not None:
            extra["HTTP_AUTHORIZATION"] = f"Bearer {secret}"
        extra.update(headers or {})
        return Client().post(
            "/mcp", data=json.dumps(body), content_type="application/json", **extra
        )

    return call

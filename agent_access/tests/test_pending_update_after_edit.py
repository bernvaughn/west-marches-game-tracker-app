"""Tests for updating a pending proposal after an admin has edited it (A37)."""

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


def test_update_pending_admin_edited_succeeds(gm_connection, club):
    """Admin-edited row (edited_payload set) can be updated by the agent.
    The admin's edits are saved to replaced_edits and cleared from edited_payload.
    """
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
    original_revision = change.revision

    updated_change, changed = update_pending(
        conn, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"}
    )

    assert changed is True
    assert updated_change.payload["name"] == "Shop 1 Updated"
    assert updated_change.edited_payload is None
    assert updated_change.replaced_edits is not None
    assert updated_change.replaced_edits["payload"]["name"] == "Shop 1 Admin Edit"
    assert updated_change.revision == original_revision + 1
    assert updated_change.changed_at is not None
    assert updated_change.status == ProposedChange.Status.PENDING
    # Admin edited fields should be tracked
    assert getattr(updated_change, "admin_edits_replaced", False) is True
    assert "name" in getattr(updated_change, "admin_edited_fields", [])

    # Audit should record the replaced edits
    audit = TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=change.pk,
    ).first()
    assert audit is not None
    assert audit.metadata["admin_edits_replaced"] is True
    assert "name" in audit.metadata["admin_edited_fields"]
    assert audit.metadata["replaced_edits"]["payload"]["name"] == "Shop 1 Admin Edit"


def test_update_pending_admin_edited_multiple_fields(gm_connection, club):
    """Admin edited multiple fields; all are tracked in admin_edited_fields."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        before={},
        status=ProposedChange.Status.PENDING,
        edited_payload={
            **FULL_SHOP_PAYLOAD,
            "name": "Admin Name",
            "description": "Admin Description",
        },
    )

    updated_change, changed = update_pending(
        conn,
        change.pk,
        {**FULL_SHOP_PAYLOAD, "name": "Agent Name", "description": "Agent Description"},
    )

    assert changed is True
    assert getattr(updated_change, "admin_edits_replaced", False) is True
    assert sorted(getattr(updated_change, "admin_edited_fields", [])) == [
        "description",
        "name",
    ]


def test_update_pending_admin_edited_noop_keeps_edits(gm_connection, club):
    """Identical retry (same payload and note) is a no-op and keeps admin's edits."""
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
    original_payload = change.payload.copy()
    original_revision = change.revision

    # No-op: same payload and note (note is empty by default)
    updated_change, changed = update_pending(conn, change.pk, FULL_SHOP_PAYLOAD.copy())

    assert changed is False
    assert updated_change.payload == original_payload
    assert updated_change.revision == original_revision
    assert updated_change.changed_at is None
    # Admin's edits should remain
    assert updated_change.edited_payload is not None
    assert updated_change.edited_payload["name"] == "Shop 1 Admin Edit"
    # replaced_edits should not be set
    assert updated_change.replaced_edits is None
    # Transient attributes on no-op
    assert getattr(updated_change, "admin_edits_replaced", False) is False
    assert getattr(updated_change, "admin_edited_fields", []) == []


def test_update_pending_admin_edited_noop_with_note(gm_connection, club):
    """Identical retry with same note keeps admin's edits."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        before={},
        status=ProposedChange.Status.PENDING,
        note="Original note",
        edited_payload={**FULL_SHOP_PAYLOAD, "name": "Shop 1 Admin Edit"},
    )

    updated_change, changed = update_pending(
        conn, change.pk, FULL_SHOP_PAYLOAD.copy(), note="Original note"
    )

    assert changed is False
    assert updated_change.edited_payload is not None
    assert updated_change.replaced_edits is None


def test_update_pending_list_proposed_changes_shows_edited_payload(gm_connection, club):
    """list_proposed_changes returns edited_payload while pending and edited."""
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

    # This is tested at the MCP level, but we can verify the model property
    assert change.effective_payload["name"] == "Shop 1 Admin Edit"
    assert change.edited_payload is not None


def test_update_pending_approved_still_refused(gm_connection, club):
    """Approved proposals still refuse updates."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.APPROVED,
    )

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"})

    assert "Proposal" in exc.value.message and "approved" in exc.value.message


def test_update_pending_rejected_still_refused(gm_connection, club):
    """Rejected proposals still refuse updates."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.REJECTED,
    )

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"})

    assert "Proposal" in exc.value.message and "rejected" in exc.value.message


def test_update_pending_reversed_still_refused(gm_connection, club):
    """Reversed proposals still refuse updates."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.REVERSED,
    )

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"})

    assert "Proposal" in exc.value.message and "reversed" in exc.value.message


def test_update_pending_other_connection_still_refused(gm_connection, club, game_master):
    """Another connection of the same user is still refused."""
    from agent_access.tokens import create_token

    conn2, _ = create_token(game_master, club, "Second agent")

    conn1, secret1 = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn1,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        status=ProposedChange.Status.PENDING,
        edited_payload={**FULL_SHOP_PAYLOAD, "name": "Admin Edit"},
    )

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn2, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"})

    assert f"No proposal with id {change.pk} from this connection." in exc.value.message


def test_update_pending_new_admin_edit_after_agent_update(gm_connection, club):
    """A new admin edit after agent update works and keeps history."""
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        before={},
        status=ProposedChange.Status.PENDING,
        edited_payload={**FULL_SHOP_PAYLOAD, "name": "Admin Edit 1"},
    )

    # Agent updates, replacing admin edits
    update_pending(conn, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Agent Update"})
    change.refresh_from_db()
    assert change.edited_payload is None
    assert change.replaced_edits is not None
    first_replaced = change.replaced_edits

    # Admin edits again
    from agent_access.services.changes import edit

    edit(change, conn.user, {**FULL_SHOP_PAYLOAD, "name": "Admin Edit 2"})
    change.refresh_from_db()

    # New edit should be in edited_payload, old replaced_edits preserved
    assert change.edited_payload is not None
    assert change.edited_payload["name"] == "Admin Edit 2"
    assert change.replaced_edits == first_replaced


# --- MCP end-to-end tests ---


def test_update_pending_mcp_admin_edited_succeeds(call, mcp_raw, gm_connection, club):
    """MCP tool succeeds when admin edited, returns admin_edits_replaced and admin_edited_fields."""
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
    assert not err
    data = res["structuredContent"]
    assert data["proposed_change_id"] == change.pk
    assert data["payload"]["name"] == "Shop 1 Updated"
    assert data["revision"] == 1
    assert data["changed"] is True
    assert data["changed_at"] is not None
    assert data["admin_edits_replaced"] is True
    assert "name" in data["admin_edited_fields"]


def test_update_pending_mcp_admin_edited_noop(call, mcp_raw, gm_connection, club):
    """MCP tool returns changed: false for identical payload, keeps admin edits."""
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
        payload=FULL_SHOP_PAYLOAD.copy(),
    )
    assert not err
    data = res["structuredContent"]
    assert data["changed"] is False
    assert data["revision"] == 0
    assert data["admin_edits_replaced"] is False
    assert data["admin_edited_fields"] == []

    # Verify admin edits still there
    change.refresh_from_db()
    assert change.edited_payload is not None
    assert change.edited_payload["name"] == "Admin Edit"


def test_update_pending_mcp_approved_refused(call, mcp_raw, gm_connection, club):
    """MCP tool still refuses approved proposals."""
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
    assert "approved" in res["content"][0]["text"].lower()


def test_update_pending_mcp_tool_description_updated(mcp_raw, gm_connection):
    """Tool description no longer lists the old refusal, includes new fields."""
    _, secret = gm_connection
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    result = mcp_raw(secret, body, headers=H).json()["result"]
    tool = next(t for t in result["tools"] if t["name"] == "update_pending_proposal")
    desc = tool.get("description", "")
    # Old refusal should be gone
    assert "An admin has already edited this proposal" not in desc
    # New fields should be mentioned
    assert "admin_edits_replaced" in desc
    assert "admin_edited_fields" in desc
    assert "replaced_edits" in desc


# --- View-level tests ---


@pytest.mark.django_db
def test_detail_shows_agent_updated_notice(club_admin, club, login, gm_connection):
    """Detail page shows notice after agent updates an admin-edited proposal."""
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

    # Agent updates the proposal
    updated_change, changed = update_pending(
        conn, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"}
    )

    # GET the detail page as club admin
    client = login(club_admin)
    url = f"/c/{club.slug}/agent/proposed-changes/{change.pk}/"
    response = client.get(url)
    assert response.status_code == 200
    assert b"Updated by the agent after your edits" in response.content
    assert b"Your earlier edits, replaced when the agent updated it" in response.content
    assert b"Shop 1 Admin Edit" in response.content
    assert b"Shop 1 Updated" in response.content


@pytest.mark.django_db
def test_detail_only_shows_admin_edited_fields(club_admin, club, login, gm_connection):
    """The replaced-edits block lists only fields the admin changed.

    Admin edits only `name`. Agent changes `description` only (leaves `name`
    as the admin set it). The block must show `Name` but NOT `Description`.
    """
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

    # Agent changes only `description` (a field the admin never touched),
    # leaving `name` at the admin's value.
    update_pending(
        conn,
        change.pk,
        {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Admin Edit", "description": "Agent new desc"},
    )

    client = login(club_admin)
    url = f"/c/{club.slug}/agent/proposed-changes/{change.pk}/"
    response = client.get(url)
    assert response.status_code == 200
    # Admin's edited field is shown
    assert b"Shop 1 Admin Edit" in response.content
    # The agent's change to description should NOT appear in replaced_rows
    replaced_rows = response.context["replaced_rows"]
    replaced_labels = {r["label"] for r in replaced_rows}
    assert "Name" in replaced_labels
    assert "Description" not in replaced_labels
    # The block still shows (replaced_edits is set)
    assert b"Your earlier edits, replaced when the agent updated it" in response.content


@pytest.mark.django_db
def test_detail_shows_admin_field_when_agent_adopts_value(club_admin, club, login, gm_connection):
    """The replaced-edits block still lists a field even when the agent
    adopts the admin's value for it.

    Admin edits `name` to "Admin Name". Agent sends `name` = "Admin Name"
    (same as admin's value) plus a new `description`. The `Name` row must
    still appear because the admin changed it.
    """
    conn, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload=FULL_SHOP_PAYLOAD.copy(),
        before={},
        status=ProposedChange.Status.PENDING,
        edited_payload={**FULL_SHOP_PAYLOAD, "name": "Admin Name"},
    )

    # Agent adopts the admin's name value, changes description
    update_pending(
        conn,
        change.pk,
        {**FULL_SHOP_PAYLOAD, "name": "Admin Name", "description": "Agent new desc"},
    )

    client = login(club_admin)
    url = f"/c/{club.slug}/agent/proposed-changes/{change.pk}/"
    response = client.get(url)
    assert response.status_code == 200
    # Name row still appears even though agent adopted admin's value
    assert b"Admin Name" in response.content
    # Description should NOT appear as a replaced row (admin never edited it)
    replaced_rows = response.context["replaced_rows"]
    replaced_labels = {r["label"] for r in replaced_rows}
    assert "Name" in replaced_labels
    assert "Description" not in replaced_labels
    # Block shows
    assert b"Your earlier edits, replaced when the agent updated it" in response.content


@pytest.mark.django_db
def test_list_shows_updated_after_your_edits_badge(club_admin, club, login, gm_connection):
    """List page shows 'Updated after your edits' badge."""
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

    # Agent updates the proposal
    update_pending(conn, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"})

    # GET the list page as club admin
    client = login(club_admin)
    url = f"/c/{club.slug}/agent/proposed-changes/"
    response = client.get(url)
    assert response.status_code == 200
    assert b"Updated after your edits" in response.content


@pytest.mark.django_db
def test_detail_after_new_admin_edit_hides_notice_keeps_block(
    club_admin, club, login, gm_connection
):
    """After a new admin edit, the notice is hidden but the replaced-edits block remains."""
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

    # Agent updates the proposal
    update_pending(conn, change.pk, {**FULL_SHOP_PAYLOAD, "name": "Shop 1 Updated"})

    # Admin edits again
    from agent_access.services.changes import edit

    edit(change, conn.user, {**FULL_SHOP_PAYLOAD, "name": "Admin Edit 2"})
    change.refresh_from_db()

    # GET the detail page as club admin
    client = login(club_admin)
    url = f"/c/{club.slug}/agent/proposed-changes/{change.pk}/"
    response = client.get(url)
    assert response.status_code == 200
    # Notice should NOT be shown (edited_payload is set again)
    assert b"Updated by the agent after your edits" not in response.content
    # Replaced-edits block should still be visible
    assert b"Your earlier edits, replaced when the agent updated it" in response.content
    assert b"Shop 1 Admin Edit" in response.content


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

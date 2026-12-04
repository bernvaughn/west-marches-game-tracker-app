"""MCP tests for listing proposed changes."""

import json

import pytest
from django.utils import timezone

from agent_access.models import ProposedChange
from agent_access.services.changes import approve, propose, reject

pytestmark = [pytest.mark.django_db]

TODAY = timezone.localdate()
H = {"HTTP_HOST": "testserver"}


def _propose(conn, kind, payload, key=None):
    return propose(conn, kind, dict(payload), idempotency_key=key)


@pytest.fixture
def mcp_raw_client():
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


@pytest.fixture
def call(mcp_raw_client):
    def _call(secret, tool, **arguments):
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
        response = mcp_raw_client(secret, body)
        data = response.json()
        return response.status_code, data.get("result", data)

    return _call


# =============================================================================
# list_proposed_changes
# =============================================================================


def test_list_proposed_changes_rows_include_expected_fields(call, gm_connection, club):
    """Rows include payload, before, review_url, created, decided."""
    conn, secret = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Test Shop", "description": "A shop"},
        before={"existing": "data"},
        applied={"created": "shop"},
        note="Please approve",
        status=ProposedChange.Status.APPROVED,
    )
    change.approved_at = change.created  # set a decided time
    change.save(update_fields=["approved_at"])

    _, res = call(secret, "list_proposed_changes", status="all")
    data = res["structuredContent"]
    assert len(data["proposed_changes"]) == 1
    row = data["proposed_changes"][0]

    expected_fields = {
        "proposed_change_id",
        "kind",
        "status",
        "payload",
        "before",
        "applied",
        "note",
        "review_url",
        "created",
        "decided",
        "decision_note",
        "edited_payload",
        "effective_payload",
        "revision",
        "changed_at",
        "target_type",
        "target_id",
        "created_id",
        "children",
    }
    assert set(row.keys()) == expected_fields

    assert row["proposed_change_id"] == change.pk
    assert row["kind"] == "shop_create"
    assert row["status"] == "approved"
    assert row["payload"]["name"] == "Test Shop"
    assert row["before"]["existing"] == "data"
    assert row["applied"]["created"] == "shop"
    assert row["note"] == "Please approve"
    assert row["review_url"] != ""
    assert row["created"] is not None
    assert row["decided"] is not None


def test_list_proposed_changes_combined_filters(call, gm_connection, club):
    """Status and kind filters work together."""
    conn, secret = gm_connection
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "A"},
        status=ProposedChange.Status.PENDING,
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_stock_update",
        payload={"name": "B"},
        status=ProposedChange.Status.PENDING,
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "C"},
        status=ProposedChange.Status.APPROVED,
    )

    _, res = call(secret, "list_proposed_changes", status="pending", kind="shop_create")
    data = res["structuredContent"]
    assert len(data["proposed_changes"]) == 1
    assert data["proposed_changes"][0]["payload"]["name"] == "A"
    assert data["status"] == "pending"
    assert data["kind"] == "shop_create"

    _, res = call(secret, "list_proposed_changes", status="all", kind="shop_stock_update")
    data = res["structuredContent"]
    assert len(data["proposed_changes"]) == 1
    assert data["proposed_changes"][0]["payload"]["name"] == "B"
    assert data["status"] == "all"
    assert data["kind"] == "shop_stock_update"


def test_list_proposed_changes_status_all_includes_everything(call, gm_connection, club):
    """status='all' returns all statuses."""
    conn, secret = gm_connection
    ProposedChange.objects.create(
        club=club, connection=conn, kind="shop_create", payload={"name": "P"}, status="pending"
    )
    ProposedChange.objects.create(
        club=club, connection=conn, kind="shop_create", payload={"name": "A"}, status="approved"
    )
    ProposedChange.objects.create(
        club=club, connection=conn, kind="shop_create", payload={"name": "R"}, status="rejected"
    )

    _, res = call(secret, "list_proposed_changes", status="all")
    data = res["structuredContent"]
    statuses = {r["status"] for r in data["proposed_changes"]}
    assert statuses == {"pending", "approved", "rejected"}


def test_list_proposed_changes_limit_clamp(call, gm_connection, club):
    """limit is clamped to 1..100."""
    conn, secret = gm_connection
    for i in range(150):
        ProposedChange.objects.create(
            club=club, connection=conn, kind="shop_create", payload={"name": f"Shop {i}"}
        )

    _, res = call(secret, "list_proposed_changes", limit=500)
    assert len(res["structuredContent"]["proposed_changes"]) == 100

    _, res = call(secret, "list_proposed_changes", limit=0)
    assert len(res["structuredContent"]["proposed_changes"]) == 1

    _, res = call(secret, "list_proposed_changes", limit=-5)
    assert len(res["structuredContent"]["proposed_changes"]) == 1


def test_list_proposed_changes_order_by_created_desc(call, gm_connection, club):
    """Results ordered by created desc, then pk desc."""
    conn, secret = gm_connection
    ProposedChange.objects.create(
        club=club, connection=conn, kind="shop_create", payload={"name": "A"}
    )
    ProposedChange.objects.create(
        club=club, connection=conn, kind="shop_create", payload={"name": "B"}
    )
    ProposedChange.objects.create(
        club=club, connection=conn, kind="shop_create", payload={"name": "C"}
    )

    _, res = call(secret, "list_proposed_changes", status="all")
    names = [r["payload"]["name"] for r in res["structuredContent"]["proposed_changes"]]
    assert names == ["C", "B", "A"]


def test_list_proposed_changes_other_connection_isolated(call, gm_connection, club):
    """Other connections' changes are not visible."""
    conn, secret = gm_connection
    ProposedChange.objects.create(
        club=club, connection=conn, kind="shop_create", payload={"name": "Mine"}
    )
    # Create a second connection
    from accounts.models import Membership, User
    from agent_access.tokens import create_token

    other_user = User.objects.create_user("other@example.com", password="pw", display_name="Other")
    Membership.objects.create(user=other_user, club=club, is_game_master=True)
    other_conn, _ = create_token(other_user, club, "Other agent")
    ProposedChange.objects.create(
        club=club, connection=other_conn, kind="shop_create", payload={"name": "Theirs"}
    )

    _, res = call(secret, "list_proposed_changes", status="all")
    data = res["structuredContent"]
    assert len(data["proposed_changes"]) == 1
    assert data["proposed_changes"][0]["payload"]["name"] == "Mine"


def test_list_proposed_changes_other_club_isolated(call, gm_connection, other_club_gm_connection):
    """Other clubs' changes are not visible."""
    conn, secret = gm_connection
    ProposedChange.objects.create(
        club=conn.club, connection=conn, kind="shop_create", payload={"name": "Mine"}
    )
    other_conn, other_secret = other_club_gm_connection
    ProposedChange.objects.create(
        club=other_conn.club, connection=other_conn, kind="shop_create", payload={"name": "Theirs"}
    )

    _, res = call(secret, "list_proposed_changes", status="all")
    assert len(res["structuredContent"]["proposed_changes"]) == 1

    _, res = call(other_secret, "list_proposed_changes", status="all")
    assert len(res["structuredContent"]["proposed_changes"]) == 1


def test_list_proposed_changes_invalid_status(call, gm_connection):
    """Invalid status returns error."""
    _, secret = gm_connection
    _, res = call(secret, "list_proposed_changes", status="invalid")
    assert res.get("isError")
    text = res["content"][0]["text"]
    assert "pending" in text and "approved" in text and "rejected" in text and "reversed" in text


def test_list_proposed_changes_invalid_kind(call, gm_connection):
    """Invalid kind returns error."""
    _, secret = gm_connection
    _, res = call(secret, "list_proposed_changes", kind="invalid")
    assert res.get("isError")
    text = res["content"][0]["text"]
    assert "shop_create" in text or "downtime_action_create" in text


def test_list_proposed_changes_decided_field_approved(call, gm_connection, club):
    """decided field is approved_at for approved changes."""
    conn, secret = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Shop"},
        status=ProposedChange.Status.APPROVED,
    )
    change.approved_at = change.created
    change.save(update_fields=["approved_at"])

    _, res = call(secret, "list_proposed_changes", status="approved")
    row = res["structuredContent"]["proposed_changes"][0]
    assert row["decided"] == change.approved_at.isoformat()


def test_list_proposed_changes_decided_field_rejected(call, gm_connection, club):
    """decided field is rejected_at for rejected changes."""
    conn, secret = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Shop"},
        status=ProposedChange.Status.REJECTED,
    )
    change.rejected_at = change.created
    change.save(update_fields=["rejected_at"])

    _, res = call(secret, "list_proposed_changes", status="rejected")
    row = res["structuredContent"]["proposed_changes"][0]
    assert row["decided"] == change.rejected_at.isoformat()


def test_list_proposed_changes_decided_field_reversed(call, gm_connection, club):
    """decided field is reversed_at for reversed changes."""
    conn, secret = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Shop"},
        status=ProposedChange.Status.REVERSED,
    )
    change.reversed_at = change.created
    change.save(update_fields=["reversed_at"])

    _, res = call(secret, "list_proposed_changes", status="reversed")
    row = res["structuredContent"]["proposed_changes"][0]
    assert row["decided"] == change.reversed_at.isoformat()


def test_list_proposed_changes_decided_field_pending_is_none(call, gm_connection, club):
    """decided field is None for pending changes."""
    conn, secret = gm_connection
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Shop"},
        status=ProposedChange.Status.PENDING,
    )

    _, res = call(secret, "list_proposed_changes", status="pending")
    row = res["structuredContent"]["proposed_changes"][0]
    assert row["decided"] is None


def test_list_proposed_changes_edited_payload_and_revision(call, gm_connection, club):
    """edited_payload, revision, changed_at appear when set."""
    conn, secret = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Original"},
        status=ProposedChange.Status.PENDING,
    )
    change.edited_payload = {"name": "Edited"}
    change.revision = 2
    change.changed_at = timezone.now()
    change.save()

    _, res = call(secret, "list_proposed_changes", status="pending")
    row = res["structuredContent"]["proposed_changes"][0]
    assert row["edited_payload"] == {"name": "Edited"}
    assert row["effective_payload"] == {"name": "Edited"}
    assert row["revision"] == 2
    assert row["changed_at"] is not None


def test_list_proposed_changes_target_type_and_id(call, gm_connection, club_admin, club):
    """target_type and target_id present for approved create."""
    conn, secret = gm_connection
    change, _ = _propose(conn, "shop_create", {"name": "Test Shop"})
    change = approve(change, club_admin)

    _, res = call(secret, "list_proposed_changes", status="approved")
    row = res["structuredContent"]["proposed_changes"][0]
    assert row["target_type"] == "shops.shop"
    assert row["target_id"] == change.target_id
    assert row["created_id"] == change.target_id


def test_list_proposed_changes_bundle_children_hidden(call, gm_connection, club):
    """Bundle children (parent set) are not listed; parent has children array."""
    conn, secret = gm_connection
    parent = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="bundle",
        payload={"name": "Bundle"},
        status=ProposedChange.Status.PENDING,
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_stock_update",
        payload={"name": "Child"},
        status=ProposedChange.Status.PENDING,
        parent=parent,
        temp_id="item-1",
    )

    _, res = call(secret, "list_proposed_changes", status="all")
    rows = res["structuredContent"]["proposed_changes"]
    assert len(rows) == 1
    assert rows[0]["proposed_change_id"] == parent.pk
    assert rows[0]["children"] is not None
    assert len(rows[0]["children"]) == 1
    child_info = rows[0]["children"][0]
    assert child_info["temp_id"] == "item-1"
    assert child_info["kind"] == "shop_stock_update"
    assert child_info["status"] == "pending"
    assert child_info["created_id"] is None


def test_list_proposed_changes_rejected_shows_decision_note(call, gm_connection, club_admin, club):
    """Rejected changes include decision_note."""
    conn, secret = gm_connection
    change, _ = _propose(conn, "shop_create", {"name": "Test Shop"})
    change = reject(change, club_admin)

    _, res = call(secret, "list_proposed_changes", status="rejected")
    row = res["structuredContent"]["proposed_changes"][0]
    assert row["decision_note"] == change.decision_note


def test_list_proposed_changes_new_fields_present(call, gm_connection, club):
    """All new fields (decision_note, edited_payload, effective_payload, revision, changed_at,
    target_type, target_id, created_id, children) are present in response.
    """
    conn, secret = gm_connection
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Shop"},
        status=ProposedChange.Status.PENDING,
    )

    _, res = call(secret, "list_proposed_changes", status="all")
    row = res["structuredContent"]["proposed_changes"][0]
    for field in (
        "decision_note",
        "edited_payload",
        "effective_payload",
        "revision",
        "changed_at",
        "target_type",
        "target_id",
        "created_id",
        "children",
    ):
        assert field in row, f"Missing field: {field}"

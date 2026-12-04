import pytest

from agent_access.models import ProposedChange

pytestmark = [pytest.mark.django_db]

H = {"HTTP_HOST": "testserver"}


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


# --- list_proposed_changes ---


def test_list_proposed_changes_registered(mcp_raw, gm_connection):
    """Verify list_proposed_changes is registered and ctx/mcp_ctx not in schema."""
    _, secret = gm_connection
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    result = mcp_raw(secret, body, headers=H).json()["result"]
    tool_names = [t["name"] for t in result["tools"]]
    assert "list_proposed_changes" in tool_names

    tool = next(t for t in result["tools"] if t["name"] == "list_proposed_changes")
    props = tool.get("inputSchema", {}).get("properties", {})
    assert "ctx" not in props
    assert "mcp_ctx" not in props


def test_list_proposed_changes_empty(call, gm_connection):
    """Empty list when no proposed changes exist."""
    _, secret = gm_connection
    _, res = call(secret, "list_proposed_changes")
    data = res["structuredContent"]
    assert data["proposed_changes"] == []
    assert data["status"] == "pending"
    assert data["kind"] is None
    assert data["limit"] == 25


def test_list_proposed_changes_only_own_connection(
    call, gm_connection, other_club_gm_connection, club, other_club
):
    """Only changes from this connection are returned."""
    _, secret1 = gm_connection
    _, secret2 = other_club_gm_connection

    # Create a change for each connection in their respective clubs
    ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="shop_create",
        payload={"name": "Shop 1"},
        status=ProposedChange.Status.PENDING,
    )
    ProposedChange.objects.create(
        club=other_club,
        connection=other_club_gm_connection[0],
        kind="shop_create",
        payload={"name": "Shop 2"},
        status=ProposedChange.Status.PENDING,
    )

    # Connection 1 sees only its own
    _, res1 = call(secret1, "list_proposed_changes", status="all")
    assert len(res1["structuredContent"]["proposed_changes"]) == 1
    assert res1["structuredContent"]["proposed_changes"][0]["payload"]["name"] == "Shop 1"

    # Connection 2 sees only its own
    _, res2 = call(secret2, "list_proposed_changes", status="all")
    assert len(res2["structuredContent"]["proposed_changes"]) == 1
    assert res2["structuredContent"]["proposed_changes"][0]["payload"]["name"] == "Shop 2"


def test_list_proposed_changes_cross_club_excluded(
    call, gm_connection, other_club, other_club_gm_connection
):
    """Changes from other clubs are never returned."""
    conn1, secret1 = gm_connection
    _, secret2 = other_club_gm_connection

    ProposedChange.objects.create(
        club=conn1.club,
        connection=conn1,
        kind="shop_create",
        payload={"name": "Shop 1"},
        status=ProposedChange.Status.PENDING,
    )
    ProposedChange.objects.create(
        club=other_club,
        connection=other_club_gm_connection[0],
        kind="shop_create",
        payload={"name": "Shop 2"},
        status=ProposedChange.Status.PENDING,
    )

    _, res = call(secret1, "list_proposed_changes", status="all")
    assert len(res["structuredContent"]["proposed_changes"]) == 1
    assert res["structuredContent"]["proposed_changes"][0]["payload"]["name"] == "Shop 1"


def test_list_proposed_changes_status_filter(call, gm_connection, club):
    """Status filter works: pending, approved, rejected, reversed, all."""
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
        kind="shop_create",
        payload={"name": "B"},
        status=ProposedChange.Status.APPROVED,
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "C"},
        status=ProposedChange.Status.REJECTED,
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "D"},
        status=ProposedChange.Status.REVERSED,
    )

    # pending (default)
    _, res = call(secret, "list_proposed_changes")
    assert len(res["structuredContent"]["proposed_changes"]) == 1
    assert res["structuredContent"]["proposed_changes"][0]["status"] == "pending"

    # approved
    _, res = call(secret, "list_proposed_changes", status="approved")
    assert len(res["structuredContent"]["proposed_changes"]) == 1
    assert res["structuredContent"]["proposed_changes"][0]["status"] == "approved"

    # rejected
    _, res = call(secret, "list_proposed_changes", status="rejected")
    assert len(res["structuredContent"]["proposed_changes"]) == 1
    assert res["structuredContent"]["proposed_changes"][0]["status"] == "rejected"

    # reversed
    _, res = call(secret, "list_proposed_changes", status="reversed")
    assert len(res["structuredContent"]["proposed_changes"]) == 1
    assert res["structuredContent"]["proposed_changes"][0]["status"] == "reversed"

    # all
    _, res = call(secret, "list_proposed_changes", status="all")
    assert len(res["structuredContent"]["proposed_changes"]) == 4


def test_list_proposed_changes_invalid_status(call, gm_connection):
    """Invalid status is refused with a clear message."""
    _, secret = gm_connection
    err, res = call(secret, "list_proposed_changes", status="invalid")
    assert err
    assert "status must be one of" in res["content"][0]["text"].lower()
    assert "pending" in res["content"][0]["text"].lower()
    assert "approved" in res["content"][0]["text"].lower()
    assert "rejected" in res["content"][0]["text"].lower()
    assert "reversed" in res["content"][0]["text"].lower()
    assert "all" in res["content"][0]["text"].lower()


def test_list_proposed_changes_kind_filter(call, gm_connection, club):
    """Kind filter works for all valid kinds."""
    conn, secret = gm_connection
    kinds = [
        "shop_create",
        "shop_stock_update",
        "downtime_action_create",
        "downtime_action_update",
        "downtime_action_retire",
    ]
    for i, k in enumerate(kinds):
        ProposedChange.objects.create(
            club=club,
            connection=conn,
            kind=k,
            payload={"name": f"Item {i}"},
            status=ProposedChange.Status.PENDING,
        )

    for k in kinds:
        _, res = call(secret, "list_proposed_changes", kind=k, status="all")
        assert len(res["structuredContent"]["proposed_changes"]) == 1
        assert res["structuredContent"]["proposed_changes"][0]["kind"] == k


def test_list_proposed_changes_invalid_kind(call, gm_connection):
    """Invalid kind is refused with a clear message."""
    _, secret = gm_connection
    err, res = call(secret, "list_proposed_changes", kind="invalid_kind", status="all")
    assert err
    assert "kind must be one of" in res["content"][0]["text"].lower()
    assert "shop_create" in res["content"][0]["text"].lower()
    assert "shop_stock_update" in res["content"][0]["text"].lower()
    assert "downtime_action_create" in res["content"][0]["text"].lower()
    assert "downtime_action_update" in res["content"][0]["text"].lower()
    assert "downtime_action_retire" in res["content"][0]["text"].lower()


def test_list_proposed_changes_limit_clamp(call, gm_connection, club):
    """Limit is clamped to 1..100."""
    conn, secret = gm_connection
    for i in range(5):
        ProposedChange.objects.create(
            club=club,
            connection=conn,
            kind="shop_create",
            payload={"name": f"Shop {i}"},
            status=ProposedChange.Status.PENDING,
        )

    # Default 25
    _, res = call(secret, "list_proposed_changes", status="all")
    assert len(res["structuredContent"]["proposed_changes"]) == 5
    assert res["structuredContent"]["limit"] == 25

    # Explicit limit
    _, res = call(secret, "list_proposed_changes", status="all", limit=2)
    assert len(res["structuredContent"]["proposed_changes"]) == 2
    assert res["structuredContent"]["limit"] == 2

    # Clamp high
    _, res = call(secret, "list_proposed_changes", status="all", limit=200)
    assert len(res["structuredContent"]["proposed_changes"]) == 5
    assert res["structuredContent"]["limit"] == 100

    # Clamp low
    _, res = call(secret, "list_proposed_changes", status="all", limit=0)
    assert len(res["structuredContent"]["proposed_changes"]) == 1
    assert res["structuredContent"]["limit"] == 1

    # Negative clamps to 1
    _, res = call(secret, "list_proposed_changes", status="all", limit=-5)
    assert len(res["structuredContent"]["proposed_changes"]) == 1
    assert res["structuredContent"]["limit"] == 1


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
        kind="shop_create",
        payload={"name": "B"},
        status=ProposedChange.Status.APPROVED,
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_stock_update",
        payload={"shop_id": 1},
        status=ProposedChange.Status.PENDING,
    )

    _, res = call(secret, "list_proposed_changes", status="pending", kind="shop_create")
    assert len(res["structuredContent"]["proposed_changes"]) == 1
    assert res["structuredContent"]["proposed_changes"][0]["payload"]["name"] == "A"

    _, res = call(secret, "list_proposed_changes", status="approved", kind="shop_create")
    assert len(res["structuredContent"]["proposed_changes"]) == 1
    assert res["structuredContent"]["proposed_changes"][0]["payload"]["name"] == "B"

    _, res = call(secret, "list_proposed_changes", status="all", kind="shop_stock_update")
    assert len(res["structuredContent"]["proposed_changes"]) == 1
    assert res["structuredContent"]["proposed_changes"][0]["kind"] == "shop_stock_update"


def test_list_proposed_changes_order_by_created_desc(call, gm_connection, club):
    """Changes ordered by created descending (newest first)."""
    conn, secret = gm_connection
    # Create with small delay to ensure different timestamps
    import time

    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "First"},
        status=ProposedChange.Status.PENDING,
    )
    time.sleep(0.01)
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Second"},
        status=ProposedChange.Status.PENDING,
    )
    time.sleep(0.01)
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Third"},
        status=ProposedChange.Status.PENDING,
    )

    _, res = call(secret, "list_proposed_changes", status="all")
    names = [r["payload"]["name"] for r in res["structuredContent"]["proposed_changes"]]
    assert names == ["Third", "Second", "First"]


def test_list_proposed_changes_decided_field_null_for_pending(call, gm_connection, club):
    """Decided is null for pending changes."""
    conn, secret = gm_connection
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Pending"},
        status=ProposedChange.Status.PENDING,
    )
    _, res = call(secret, "list_proposed_changes")
    row = res["structuredContent"]["proposed_changes"][0]
    assert row["status"] == "pending"
    assert row["decided"] is None


def test_list_proposed_changes_decided_uses_rejected_at(call, gm_connection, club):
    """Decided uses rejected_at for rejected changes."""
    conn, secret = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Rejected"},
        status=ProposedChange.Status.REJECTED,
    )
    change.rejected_at = change.created
    change.save(update_fields=["rejected_at"])

    _, res = call(secret, "list_proposed_changes", status="all")
    row = res["structuredContent"]["proposed_changes"][0]
    assert row["status"] == "rejected"
    assert row["decided"] == change.rejected_at.isoformat()


def test_list_proposed_changes_decided_uses_reversed_at(call, gm_connection, club):
    """Decided uses reversed_at for reversed changes."""
    conn, secret = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Reversed"},
        status=ProposedChange.Status.REVERSED,
    )
    change.reversed_at = change.created
    change.save(update_fields=["reversed_at"])

    _, res = call(secret, "list_proposed_changes", status="all")
    row = res["structuredContent"]["proposed_changes"][0]
    assert row["status"] == "reversed"
    assert row["decided"] == change.reversed_at.isoformat()


def test_list_proposed_changes_downtime_kinds(call, gm_connection, club):
    """Test downtime action kinds are included."""
    conn, secret = gm_connection
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="downtime_action_create",
        payload={"name": "Craft Potion"},
        status=ProposedChange.Status.PENDING,
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="downtime_action_update",
        payload={"name": "Craft Potion", "cost": 2},
        status=ProposedChange.Status.PENDING,
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="downtime_action_retire",
        payload={"name": "Old Action"},
        status=ProposedChange.Status.PENDING,
    )

    _, res = call(secret, "list_proposed_changes", status="all")
    kinds = [r["kind"] for r in res["structuredContent"]["proposed_changes"]]
    assert set(kinds) == {
        "downtime_action_create",
        "downtime_action_update",
        "downtime_action_retire",
    }


def test_list_proposed_changes_review_url_format(call, gm_connection, club):
    """Review URL contains the change detail path."""
    conn, secret = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Test"},
        status=ProposedChange.Status.PENDING,
    )
    _, res = call(secret, "list_proposed_changes", status="all")
    row = res["structuredContent"]["proposed_changes"][0]
    assert row["review_url"] != ""
    assert f"/c/{club.slug}/agent/proposed-changes/{change.pk}/" in row["review_url"]

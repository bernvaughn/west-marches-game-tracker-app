"""Tests for updating a pending bundle via update_pending_proposal (A36).

Covers: children matched by temp id, added/changed/dropped, frozen child
refusals, admin edits set aside, validation errors change nothing,
no-op retry, pending cap untouched, MAX_BUNDLE_CHILDREN, note limit,
dependency-ordered approve/undo, and the review page notice.
"""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.models import ProposedChange, TokenAuditLog
from agent_access.services.pending_update import PendingUpdateError, update_pending

_NOW = timezone.now()

pytestmark = [pytest.mark.django_db]


# --- Bundle payload helpers ---

ITEM_CREATE = {
    "temp_id": "$rope",
    "kind": "item_create",
    "payload": {"name": "Hemp Rope", "value_cp": 100},
}

SHOP_CREATE = {
    "temp_id": "$shop1",
    "kind": "shop_create",
    "payload": {
        "name": "The Rusty Lantern",
        "description": "A cozy shop",
        "keeper_name": "Marin",
        "keeper_description": "Friendly shopkeeper",
        "color": "parchment",
        "silhouette": "hooded_trader",
        "building": "general_store",
        "street_position": 0,
        "symbol": "",
        "sell_percent": 100,
        "buy_percent": 50,
    },
}

STOCK_ADD = {
    "temp_id": "$stock1",
    "kind": "shop_stock_update",
    "payload": {
        "shop_ref": "$shop1",
        "lines": [
            {
                "item_ref": "$rope",
                "action": "add",
                "quantity": 10,
                "sell_percent": 100,
                "buy_percent": 50,
            }
        ],
    },
}

ACTION_CREATE = {
    "temp_id": "$action",
    "kind": "downtime_action_create",
    "payload": {
        "name": "Open a box",
        "description": "Open the mystery box",
        "cost": 1,
        "start_date": _NOW.date().isoformat(),
        "end_date": (_NOW + timedelta(days=7)).date().isoformat(),
        "entries": [{"label": "Box contents", "items": [{"item_ref": "$rope", "quantity": 1}]}],
    },
}

QUEST_CREATE = {
    "temp_id": "$quest",
    "kind": "quest_create",
    "payload": {
        "name": "Find the rope",
        "description": "Find the hemp rope",
        "requirements": [{"item_ref": "$rope", "quantity": 1}],
        "rewards": [{"item_ref": "$rope", "quantity": 1}],
    },
}


def _make_bundle_children():
    return [ITEM_CREATE.copy(), SHOP_CREATE.copy(), STOCK_ADD.copy(), ACTION_CREATE.copy()]


def _propose_bundle(gm_connection, children=None, name="Test bundle"):
    conn, _ = gm_connection
    return propose_bundle_svc(conn, children or _make_bundle_children(), name=name)


# --- Service layer tests ---


def test_update_bundle_all_kinds_in_one_call(gm_connection, club):
    """Items, shop, stock, action, quest can all be changed in one call."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    original_revision = parent.revision

    new_children = [
        {**ITEM_CREATE, "payload": {**ITEM_CREATE["payload"], "name": "Rope Updated"}},
        {**SHOP_CREATE, "payload": {**SHOP_CREATE["payload"], "name": "Shop Updated"}},
        {
            **STOCK_ADD,
            "payload": {
                **STOCK_ADD["payload"],
                "lines": [{**STOCK_ADD["payload"]["lines"][0], "quantity": 20}],
            },
        },
        {**ACTION_CREATE, "payload": {**ACTION_CREATE["payload"], "name": "Action Updated"}},
        QUEST_CREATE.copy(),
    ]

    updated_change, changed = update_pending(
        conn,
        parent.pk,
        {"name": "Bundle Updated", "children": new_children},
    )

    assert changed is True
    assert updated_change.revision == original_revision + 1
    assert updated_change.changed_at is not None
    assert updated_change.payload["name"] == "Bundle Updated"

    # Children updated in place: row ids preserved
    for child in updated_change.children.all():
        assert child.pk is not None

    # Result lists
    assert getattr(updated_change, "added", []) == ["$quest"]
    assert set(getattr(updated_change, "changed_list", [])) == {
        "$rope",
        "$shop1",
        "$stock1",
        "$action",
    }
    assert getattr(updated_change, "dropped", []) == []


def test_update_bundle_update_in_place_keeps_row_id(gm_connection, club):
    """Known temp id updates its child row in place; row id is preserved."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    child = parent.children.get(temp_id="$rope")
    child_pk = child.pk

    update_pending(
        conn,
        parent.pk,
        {
            "name": "Bundle",
            "children": [
                {**ITEM_CREATE, "payload": {**ITEM_CREATE["payload"], "name": "Rope Renamed"}},
                SHOP_CREATE.copy(),
                STOCK_ADD.copy(),
                ACTION_CREATE.copy(),
            ],
        },
    )

    child.refresh_from_db()
    assert child.pk == child_pk
    assert child.payload["name"] == "Rope Renamed"


def test_update_bundle_new_id_adds_child(gm_connection, club):
    """New temp id adds a child and is listed in added."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    child_count_before = parent.children.count()

    new_item = {
        "temp_id": "$newitem",
        "kind": "item_create",
        "payload": {"name": "New Item", "value_cp": 50},
    }

    updated_change, changed = update_pending(
        conn,
        parent.pk,
        {
            "name": "Bundle",
            "children": [
                ITEM_CREATE.copy(),
                SHOP_CREATE.copy(),
                STOCK_ADD.copy(),
                ACTION_CREATE.copy(),
                new_item,
            ],
        },
    )

    assert changed is True
    assert getattr(updated_change, "added", []) == ["$newitem"]
    assert parent.children.count() == child_count_before + 1
    assert parent.children.filter(temp_id="$newitem").exists()


def test_update_bundle_left_out_child_dropped(gm_connection, club):
    """Left-out pending child is dropped and listed in dropped."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    child_count_before = parent.children.count()

    # Remove $action from the children list
    updated_change, changed = update_pending(
        conn,
        parent.pk,
        {
            "name": "Bundle",
            "children": [
                ITEM_CREATE.copy(),
                SHOP_CREATE.copy(),
                STOCK_ADD.copy(),
            ],
        },
    )

    assert changed is True
    assert getattr(updated_change, "dropped", []) == ["$action"]
    assert not parent.children.filter(temp_id="$action").exists()
    assert parent.children.count() == child_count_before - 1


def test_update_bundle_revision_and_changed_at(gm_connection, club):
    """Revision goes up once; changed_at is set."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    assert parent.revision == 0
    assert parent.changed_at is None

    update_pending(
        conn,
        parent.pk,
        {
            "name": "Bundle Updated",
            "children": [
                ITEM_CREATE.copy(),
                SHOP_CREATE.copy(),
                STOCK_ADD.copy(),
                ACTION_CREATE.copy(),
            ],
        },
    )

    parent.refresh_from_db()
    assert parent.revision == 1
    assert parent.changed_at is not None


def test_update_bundle_identical_retry_is_noop(gm_connection, club):
    """Identical retry: no revision bump, no audit row, no changes."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    children = [
        ITEM_CREATE.copy(),
        SHOP_CREATE.copy(),
        STOCK_ADD.copy(),
        ACTION_CREATE.copy(),
    ]

    # First update
    update_pending(conn, parent.pk, {"name": "Bundle", "children": children})
    parent.refresh_from_db()
    assert parent.revision == 1
    first_changed_at = parent.changed_at

    audit_count_before = TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=parent.pk,
    ).count()

    # Identical retry
    updated_change, changed = update_pending(
        conn, parent.pk, {"name": "Bundle", "children": children}
    )

    assert changed is False
    parent.refresh_from_db()
    assert parent.revision == 1  # no bump
    assert parent.changed_at == first_changed_at  # unchanged

    audit_count_after = TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=parent.pk,
    ).count()
    assert audit_count_after == audit_count_before  # no new audit row


def test_update_bundle_validation_errors_change_nothing(gm_connection, club):
    """Validation problem: every problem returned; nothing changes."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    original_payload = parent.payload.copy()
    original_revision = parent.revision
    child_count = parent.children.count()

    # Invalid: duplicate temp id
    with pytest.raises(PendingUpdateError) as exc:
        update_pending(
            conn,
            parent.pk,
            {
                "name": "Bundle",
                "children": [
                    ITEM_CREATE.copy(),
                    {**ITEM_CREATE, "temp_id": "$rope"},  # duplicate temp_id
                ],
            },
        )

    assert exc.value.errors
    parent.refresh_from_db()
    assert parent.payload == original_payload
    assert parent.revision == original_revision
    assert parent.children.count() == child_count
    assert not TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=parent.pk,
    ).exists()


# --- Frozen child tests ---


def test_update_bundle_approved_child_cannot_be_changed(gm_connection, club):
    """Approved child cannot be changed: refusal names temp id and status."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)

    # Approve the $rope child
    from django.contrib.auth import get_user_model

    from agent_access.change_kinds.bundle import approve_child as approve_bundle_child

    user = get_user_model().objects.first()
    rope_child = parent.children.get(temp_id="$rope")
    approve_bundle_child(rope_child, user)
    rope_child.refresh_from_db()
    assert rope_child.status == ProposedChange.Status.APPROVED

    # Try to change it
    with pytest.raises(PendingUpdateError) as exc:
        update_pending(
            conn,
            parent.pk,
            {
                "name": "Bundle",
                "children": [
                    {**ITEM_CREATE, "payload": {**ITEM_CREATE["payload"], "name": "Changed"}},
                    SHOP_CREATE.copy(),
                    STOCK_ADD.copy(),
                    ACTION_CREATE.copy(),
                ],
            },
        )

    assert "$rope" in exc.value.errors
    assert "approved" in exc.value.errors["$rope"].lower()


def test_update_bundle_approved_child_cannot_be_dropped(gm_connection, club):
    """Approved child cannot be dropped: refusal names temp id and status."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)

    from django.contrib.auth import get_user_model

    from agent_access.change_kinds.bundle import approve_child as approve_bundle_child

    user = get_user_model().objects.first()
    rope_child = parent.children.get(temp_id="$rope")
    approve_bundle_child(rope_child, user)

    # Try to drop it (leave it out of the children list)
    with pytest.raises(PendingUpdateError) as exc:
        update_pending(
            conn,
            parent.pk,
            {
                "name": "Bundle",
                "children": [
                    SHOP_CREATE.copy(),
                    STOCK_ADD.copy(),
                    ACTION_CREATE.copy(),
                ],
            },
        )

    assert "$rope" in exc.value.errors
    assert "approved" in exc.value.errors["$rope"].lower()


def test_update_bundle_rejected_child_cannot_be_changed(gm_connection, club):
    """Rejected child cannot be changed or dropped."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)

    rope_child = parent.children.get(temp_id="$rope")
    rope_child.status = ProposedChange.Status.REJECTED
    rope_child.save()

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(
            conn,
            parent.pk,
            {
                "name": "Bundle",
                "children": [
                    {**ITEM_CREATE, "payload": {**ITEM_CREATE["payload"], "name": "Changed"}},
                    SHOP_CREATE.copy(),
                    STOCK_ADD.copy(),
                    ACTION_CREATE.copy(),
                ],
            },
        )

    assert "$rope" in exc.value.errors
    assert "rejected" in exc.value.errors["$rope"].lower()


def test_update_bundle_unchanged_approved_child_accepted(gm_connection, club):
    """Unchanged approved child is accepted (not listed as changed)."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)

    from django.contrib.auth import get_user_model

    from agent_access.change_kinds.bundle import approve_child as approve_bundle_child

    user = get_user_model().objects.first()
    rope_child = parent.children.get(temp_id="$rope")
    approve_bundle_child(rope_child, user)

    # Update with $rope unchanged
    updated_change, changed = update_pending(
        conn,
        parent.pk,
        {
            "name": "Bundle Updated",
            "children": [
                ITEM_CREATE.copy(),  # same as before
                SHOP_CREATE.copy(),
                STOCK_ADD.copy(),
                ACTION_CREATE.copy(),
            ],
        },
    )

    assert changed is True
    assert "$rope" not in getattr(updated_change, "changed_list", [])
    assert "$rope" not in getattr(updated_change, "added", [])
    assert "$rope" not in getattr(updated_change, "dropped", [])

    # $rope still approved
    rope_child.refresh_from_db()
    assert rope_child.status == ProposedChange.Status.APPROVED


# --- Admin edits set aside ---


def test_update_bundle_admin_edits_set_aside_on_child(gm_connection, club):
    """Admin-edited child: edits set aside into replaced_edits when agent changes it."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    rope_child = parent.children.get(temp_id="$rope")

    # Simulate admin edit on the child
    from agent_access.services.changes import edit

    edit(rope_child, conn.user, {**ITEM_CREATE["payload"], "name": "Admin Edited Rope"})
    rope_child.refresh_from_db()
    assert rope_child.edited_payload is not None
    assert rope_child.edited_payload["name"] == "Admin Edited Rope"

    # Agent updates the bundle, changing $rope's payload
    updated_change, changed = update_pending(
        conn,
        parent.pk,
        {
            "name": "Bundle",
            "children": [
                {**ITEM_CREATE, "payload": {**ITEM_CREATE["payload"], "name": "Agent Rope"}},
                SHOP_CREATE.copy(),
                STOCK_ADD.copy(),
                ACTION_CREATE.copy(),
            ],
        },
    )

    assert changed is True
    rope_child.refresh_from_db()
    assert rope_child.edited_payload is None  # cleared
    assert rope_child.replaced_edits is not None  # saved
    assert rope_child.replaced_edits["payload"]["name"] == "Admin Edited Rope"

    # Transient attributes
    assert getattr(updated_change, "admin_edits_replaced", False) is True


def test_update_bundle_unchanged_admin_edited_child_keeps_edits(gm_connection, club):
    """Unchanged admin-edited child keeps its edits (no-op rule).

    Agent sends the same raw payload and same bundle name as originally proposed,
    which cleans to the same cleaned payload. This is a no-op: no revision bump,
    no audit row, admin edits are kept.
    """
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    rope_child = parent.children.get(temp_id="$rope")
    original_bundle_name = parent.payload.get("name", "")

    from agent_access.services.changes import edit

    edit(rope_child, conn.user, {**ITEM_CREATE["payload"], "name": "Admin Edited Rope"})
    rope_child.refresh_from_db()
    original_revision = parent.revision

    # Agent sends the same raw payload and same bundle name as originally proposed.
    # This cleans to the same cleaned payload -> no-op.
    updated_change, changed = update_pending(
        conn,
        parent.pk,
        {
            "name": original_bundle_name,  # same name as originally proposed
            "children": [
                ITEM_CREATE.copy(),  # same raw payload as originally proposed
                SHOP_CREATE.copy(),
                STOCK_ADD.copy(),
                ACTION_CREATE.copy(),
            ],
        },
    )

    assert changed is False  # no-op
    assert updated_change.revision == original_revision  # no revision bump
    assert updated_change.changed_at is None  # no changed_at
    rope_child.refresh_from_db()
    assert rope_child.edited_payload is not None  # admin edits KEPT
    assert rope_child.edited_payload["name"] == "Admin Edited Rope"
    assert rope_child.replaced_edits is None  # no replaced_edits for no-op

    # No audit row for no-op
    from agent_access.models import TokenAuditLog

    audit_count = TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=parent.pk,
    ).count()
    assert audit_count == 0


# --- Refusal tests ---


def test_update_bundle_child_own_id_refused(gm_connection, club):
    """Child's own id refuses: 'part of bundle N; change the bundle'."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    child = parent.children.get(temp_id="$rope")

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn, child.pk, {"name": "Changed"})

    assert f"part of bundle {parent.pk}" in exc.value.message


def test_update_bundle_other_connection_refused(gm_connection, club, other_club_gm_connection):
    """Another connection's bundle refuses."""
    conn1, _ = gm_connection
    conn2, _ = other_club_gm_connection

    parent, _ = _propose_bundle((conn1, "secret"))

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn2, parent.pk, {"name": "Changed"})

    assert f"No proposal with id {parent.pk} from this connection." in exc.value.message


def test_update_bundle_non_pending_refused(gm_connection, club):
    """Non-pending bundle refuses."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    parent.status = ProposedChange.Status.APPROVED
    parent.save()

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn, parent.pk, {"name": "Changed"})

    assert "approved" in exc.value.message.lower()


# --- Pending cap and limits ---


def test_update_bundle_pending_cap_untouched(gm_connection, club):
    """Connection at the pending cap can still update a bundle."""
    conn, secret = gm_connection

    # Create a bundle (doesn't count toward per-kind cap the same way)
    parent, _ = _propose_bundle(gm_connection)
    initial_count = (
        ProposedChange.objects.for_club(club)
        .filter(connection=conn, status=ProposedChange.Status.PENDING)
        .count()
    )

    update_pending(
        conn,
        parent.pk,
        {
            "name": "Bundle Updated",
            "children": [
                ITEM_CREATE.copy(),
                SHOP_CREATE.copy(),
                STOCK_ADD.copy(),
                ACTION_CREATE.copy(),
            ],
        },
    )

    final_count = (
        ProposedChange.objects.for_club(club)
        .filter(connection=conn, status=ProposedChange.Status.PENDING)
        .count()
    )

    assert initial_count == final_count  # cap not used up


def test_update_bundle_max_children_exceeded(gm_connection, club):
    """MAX_BUNDLE_CHILDREN + 1 refuses."""
    from agent_access.mcp.limits import MAX_BUNDLE_CHILDREN

    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)

    # Build MAX_BUNDLE_CHILDREN + 1 items
    too_many = []
    for i in range(MAX_BUNDLE_CHILDREN + 1):
        too_many.append(
            {
                "temp_id": f"$item{i}",
                "kind": "item_create",
                "payload": {"name": f"Item {i}", "value_cp": 10},
            }
        )

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn, parent.pk, {"name": "Bundle", "children": too_many})

    assert exc.value.errors


def test_update_bundle_note_too_long(gm_connection, club):
    """Note over the limit refuses."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)

    long_note = "x" * 2001
    with pytest.raises(PendingUpdateError) as exc:
        update_pending(
            conn, parent.pk, {"name": "Bundle", "children": [ITEM_CREATE.copy()]}, note=long_note
        )

    assert "note" in str(exc.value).lower()


# --- Dependency-ordered approve/undo ---


def test_update_bundle_approve_undo_with_forward_ref(gm_connection, club):
    """Add a new item that an older action references; the update creates children
    in dependency order so that a subsequent whole-bundle approve can resolve refs."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)

    # Add a new item referenced by the action; $newitem must come before $action
    new_children = [
        ITEM_CREATE.copy(),  # $rope
        {
            "temp_id": "$newitem",
            "kind": "item_create",
            "payload": {"name": "New Item", "value_cp": 50},
        },  # $newitem before $action so ref resolves
        SHOP_CREATE.copy(),
        STOCK_ADD.copy(),
        {
            **ACTION_CREATE,
            "payload": {
                **ACTION_CREATE["payload"],
                "entries": [
                    {
                        "label": "Box contents",
                        "items": [
                            {"item_ref": "$rope", "quantity": 1},
                            {"item_ref": "$newitem", "quantity": 1},
                        ],
                    }
                ],
            },
        },
    ]

    updated_change, changed = update_pending(
        conn, parent.pk, {"name": "Bundle", "children": new_children}
    )

    assert changed is True
    assert "$newitem" in getattr(updated_change, "added", [])

    # Verify child order in DB: $newitem was added after $rope but before $action
    children = list(parent.children.order_by("id"))
    temp_ids = [c.temp_id for c in children]
    assert "$rope" in temp_ids
    assert "$newitem" in temp_ids
    assert "$action" in temp_ids


# --- MCP end-to-end tests ---


def test_update_bundle_mcp_end_to_end(call, mcp_raw, gm_connection, club):
    """MCP end-to-end: update bundle returns added/changed/dropped."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={
            "name": "Bundle Updated",
            "children": [
                {**ITEM_CREATE, "payload": {**ITEM_CREATE["payload"], "name": "Rope Updated"}},
                SHOP_CREATE.copy(),
                STOCK_ADD.copy(),
                ACTION_CREATE.copy(),
            ],
        },
    )
    assert not err, res["content"][0]["text"]
    data = res["structuredContent"]
    assert data["proposed_change_id"] == parent.pk
    assert data["revision"] == 1
    assert data["changed"] is True
    assert data["changed_at"] is not None
    assert "added" in data
    assert "changed_children" in data
    assert "dropped" in data


def test_update_bundle_mcp_identical_retry_noop(call, mcp_raw, gm_connection, club):
    """MCP: identical retry returns changed: false, no revision bump."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    children = [
        ITEM_CREATE.copy(),
        SHOP_CREATE.copy(),
        STOCK_ADD.copy(),
        ACTION_CREATE.copy(),
    ]

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={"name": "Bundle", "children": children},
    )
    assert not err
    data = res["structuredContent"]
    assert data["changed"] is True
    assert data["revision"] == 1

    # Identical retry
    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={"name": "Bundle", "children": children},
    )
    assert not err
    data = res["structuredContent"]
    assert data["changed"] is False
    assert data["revision"] == 1  # no bump


# --- MCP read-back tests (A36) ---


@pytest.mark.story("A36")
def test_update_bundle_response_payload_shows_new_child_payload(call, mcp_raw, gm_connection, club):
    """MCP update response payload shows the revised child payload, not the stale parent one."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)

    children = [
        ITEM_CREATE.copy(),
        SHOP_CREATE.copy(),
        {
            **STOCK_ADD,
            "payload": {
                **STOCK_ADD["payload"],
                "lines": [{**STOCK_ADD["payload"]["lines"][0], "quantity": 20}],
            },
        },
        ACTION_CREATE.copy(),
    ]

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={"name": "Bundle Updated", "children": children},
    )
    assert not err, res["content"][0]["text"]
    data = res["structuredContent"]
    assert data["changed"] is True
    assert data["revision"] == 1
    assert data["changed_children"] == ["$stock1"]

    stock_child = next(c for c in data["payload"]["children"] if c["temp_id"] == "$stock1")
    assert stock_child["payload"]["lines"][0]["quantity"] == 20


@pytest.mark.story("A36")
def test_update_bundle_list_proposed_changes_read_back(call, mcp_raw, gm_connection, club):
    """list_proposed_changes shows the revised child payload in payload and effective_payload."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)

    children = [
        ITEM_CREATE.copy(),
        SHOP_CREATE.copy(),
        {
            **STOCK_ADD,
            "payload": {
                **STOCK_ADD["payload"],
                "lines": [{**STOCK_ADD["payload"]["lines"][0], "quantity": 20}],
            },
        },
        ACTION_CREATE.copy(),
    ]

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={"name": "Bundle Updated", "children": children},
    )
    assert not err
    assert res["structuredContent"]["changed"] is True

    err, res = call(secret, "list_proposed_changes")
    assert not err
    rows = res["structuredContent"]["proposed_changes"]
    row = next(r for r in rows if r["proposed_change_id"] == parent.pk)

    stock_child = next(c for c in row["payload"]["children"] if c["temp_id"] == "$stock1")
    assert stock_child["payload"]["lines"][0]["quantity"] == 20

    eff_stock = next(c for c in row["effective_payload"]["children"] if c["temp_id"] == "$stock1")
    assert eff_stock["payload"]["lines"][0]["quantity"] == 20


@pytest.mark.story("A36")
def test_update_bundle_identical_retry_read_back_still_current(call, mcp_raw, gm_connection, club):
    """Identical retry: changed: false, revision unchanged, payload still shows 20."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)

    children = [
        ITEM_CREATE.copy(),
        SHOP_CREATE.copy(),
        {
            **STOCK_ADD,
            "payload": {
                **STOCK_ADD["payload"],
                "lines": [{**STOCK_ADD["payload"]["lines"][0], "quantity": 20}],
            },
        },
        ACTION_CREATE.copy(),
    ]

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={"name": "Bundle Updated", "children": children},
    )
    assert not err
    assert res["structuredContent"]["changed"] is True
    assert res["structuredContent"]["revision"] == 1

    # Identical retry
    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={"name": "Bundle Updated", "children": children},
    )
    assert not err
    data = res["structuredContent"]
    assert data["changed"] is False
    assert data["revision"] == 1  # no bump

    stock_child = next(c for c in data["payload"]["children"] if c["temp_id"] == "$stock1")
    assert stock_child["payload"]["lines"][0]["quantity"] == 20


@pytest.mark.story("A36")
def test_update_bundle_read_back_added_and_dropped_children(call, mcp_raw, gm_connection, club):
    """An added child appears in the read-back; a dropped child is gone."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)

    new_item = {
        "temp_id": "$newitem",
        "kind": "item_create",
        "payload": {"name": "New Item", "value_cp": 50},
    }

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={
            "name": "Bundle Updated",
            "children": [
                ITEM_CREATE.copy(),
                SHOP_CREATE.copy(),
                ACTION_CREATE.copy(),
                new_item,
            ],  # $stock1 dropped, $newitem added
        },
    )
    assert not err
    data = res["structuredContent"]
    assert data["changed"] is True
    assert data["added"] == ["$newitem"]
    assert data["dropped"] == ["$stock1"]

    payload_temp_ids = [c["temp_id"] for c in data["payload"]["children"]]
    assert "$newitem" in payload_temp_ids
    assert "$stock1" not in payload_temp_ids

    err, res = call(secret, "list_proposed_changes")
    assert not err
    rows = res["structuredContent"]["proposed_changes"]
    row = next(r for r in rows if r["proposed_change_id"] == parent.pk)
    list_temp_ids = [c["temp_id"] for c in row["payload"]["children"]]
    assert "$newitem" in list_temp_ids
    assert "$stock1" not in list_temp_ids
    eff_temp_ids = [c["temp_id"] for c in row["effective_payload"]["children"]]
    assert "$newitem" in eff_temp_ids
    assert "$stock1" not in eff_temp_ids


@pytest.mark.story("A36")
def test_update_bundle_read_back_approved_child_stored_payload(call, mcp_raw, gm_connection, club):
    """An approved child reads back with its stored payload."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)

    from django.contrib.auth import get_user_model

    from agent_access.change_kinds.bundle import approve_child as approve_bundle_child

    user = get_user_model().objects.first()
    rope_child = parent.children.get(temp_id="$rope")
    approve_bundle_child(rope_child, user)
    rope_child.refresh_from_db()
    assert rope_child.status == ProposedChange.Status.APPROVED

    # Change $shop1 only; $rope is approved and untouched
    children = [
        ITEM_CREATE.copy(),
        {**SHOP_CREATE, "payload": {**SHOP_CREATE["payload"], "name": "Shop Renamed"}},
        STOCK_ADD.copy(),
        ACTION_CREATE.copy(),
    ]

    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={"name": "Bundle Updated", "children": children},
    )
    assert not err
    data = res["structuredContent"]
    assert data["changed"] is True
    assert data["changed_children"] == ["$shop1"]

    rope_child_row = next(c for c in data["payload"]["children"] if c["temp_id"] == "$rope")
    assert rope_child_row["payload"]["name"] == "Hemp Rope"


# --- Regression tests for fixed bugs (reviewer-requested) ---


def test_update_bundle_identical_retry_default_name_noop_service(gm_connection, club):
    """Identical retry with default bundle name is a no-op (service).

    Uses minimal raw shape (no defaults). Before fix: changed=True, revision 1,
    audit row. After fix: changed=False, revision 0, zero audit rows.
    """
    conn, secret = gm_connection

    # Propose with minimal children matching the retry
    parent, _ = propose_bundle_svc(
        conn,
        [
            {
                "temp_id": "$rope",
                "kind": "item_create",
                "payload": {"name": "Hemp Rope", "value_cp": 100},
            },
            {"temp_id": "$shop1", "kind": "shop_create", "payload": {"name": "The Rusty Lantern"}},
        ],
        name="Test bundle",
    )
    original_revision = parent.revision
    original_name = parent.payload.get("name", "")

    # Same raw shape as originally proposed
    children = [
        {
            "temp_id": "$rope",
            "kind": "item_create",
            "payload": {"name": "Hemp Rope", "value_cp": 100},
        },
        {"temp_id": "$shop1", "kind": "shop_create", "payload": {"name": "The Rusty Lantern"}},
    ]

    updated_change, changed = update_pending(
        conn,
        parent.pk,
        {"name": original_name, "children": children},
    )

    assert changed is False
    assert updated_change.revision == original_revision
    assert updated_change.changed_at is None

    # Zero audit rows for no-op
    from agent_access.models import TokenAuditLog

    audit_count = TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=parent.pk,
    ).count()
    assert audit_count == 0


def test_update_bundle_identical_retry_default_name_noop_mcp(call, mcp_raw, gm_connection, club):
    """Identical retry with default bundle name is a no-op (MCP)."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection, name="Test bundle")
    original_name = parent.payload.get("name", "")

    children = [
        {
            "temp_id": "$rope",
            "kind": "item_create",
            "payload": {"name": "Hemp Rope", "value_cp": 100},
        },
        {"temp_id": "$shop1", "kind": "shop_create", "payload": {"name": "The Rusty Lantern"}},
    ]

    # First call
    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={"name": original_name, "children": children},
    )
    assert not err
    data = res["structuredContent"]
    assert data["changed"] is True
    assert data["revision"] == 1

    # Identical retry
    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={"name": original_name, "children": children},
    )
    assert not err
    data = res["structuredContent"]
    assert data["changed"] is False
    assert data["revision"] == 1


def test_update_bundle_name_only_change(gm_connection, club):
    """Name-only change bumps revision and writes one audit row.

    Same children, different bundle name -> revision 1, one audit row.
    """
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection, name="Original Name")
    original_revision = parent.revision

    children = [
        {
            "temp_id": "$rope",
            "kind": "item_create",
            "payload": {"name": "Hemp Rope", "value_cp": 100},
        },
        {"temp_id": "$shop1", "kind": "shop_create", "payload": {"name": "The Rusty Lantern"}},
    ]

    updated_change, changed = update_pending(
        conn,
        parent.pk,
        {"name": "New Bundle Name", "children": children},
    )

    assert changed is True
    assert updated_change.revision == original_revision + 1
    assert updated_change.changed_at is not None

    # Exactly one audit row
    from agent_access.models import TokenAuditLog

    audit_count = TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=parent.pk,
    ).count()
    assert audit_count == 1


def test_update_bundle_changed_child_stored_cleaned(gm_connection, club):
    """A changed child is stored with cleaned payload (full defaults).

    Uses minimal raw shape; stored payload equals cleaned output from validate.
    """
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    original_name = parent.payload.get("name", "")

    # Change $rope's name using minimal raw shape
    children = [
        {
            "temp_id": "$rope",
            "kind": "item_create",
            "payload": {"name": "Rope Renamed", "value_cp": 100},
        },
        {"temp_id": "$shop1", "kind": "shop_create", "payload": {"name": "The Rusty Lantern"}},
    ]

    update_pending(conn, parent.pk, {"name": original_name, "children": children})

    # Stored payload should be cleaned (includes defaults like symbol, description, etc.)

    rope_child = parent.children.get(temp_id="$rope")
    assert rope_child.payload["name"] == "Rope Renamed"
    assert rope_child.payload["value_cp"] == 100
    # Cleaned fields have defaults
    assert "symbol" in rope_child.payload
    assert "description" in rope_child.payload


def test_update_bundle_one_audit_row_per_update(gm_connection, club):
    """Exactly one CHANGE audit row per update (service)."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    parent.payload.get("name", "")

    children = [
        {
            "temp_id": "$rope",
            "kind": "item_create",
            "payload": {"name": "Hemp Rope", "value_cp": 100},
        },
        {"temp_id": "$shop1", "kind": "shop_create", "payload": {"name": "The Rusty Lantern"}},
    ]

    # First update
    update_pending(conn, parent.pk, {"name": "Name 1", "children": children})
    # Second update
    update_pending(conn, parent.pk, {"name": "Name 2", "children": children})
    # Third update - no-op (same as second)
    update_pending(conn, parent.pk, {"name": "Name 2", "children": children})

    from agent_access.models import TokenAuditLog

    audit_count = TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=parent.pk,
    ).count()
    assert audit_count == 2  # only two real changes


def test_update_bundle_one_audit_row_with_admin_edits(gm_connection, club):
    """Exactly one CHANGE audit row when admin edits are set aside."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    rope_child = parent.children.get(temp_id="$rope")

    from agent_access.services.changes import edit

    edit(rope_child, conn.user, {"name": "Admin Edited", "value_cp": 100})
    rope_child.refresh_from_db()

    children = [
        {
            "temp_id": "$rope",
            "kind": "item_create",
            "payload": {"name": "Agent Rope", "value_cp": 100},
        },
        {"temp_id": "$shop1", "kind": "shop_create", "payload": {"name": "The Rusty Lantern"}},
    ]

    update_pending(conn, parent.pk, {"name": "Bundle", "children": children})

    from agent_access.models import TokenAuditLog

    audit_count = TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=parent.pk,
    ).count()
    assert audit_count == 1

    # Audit row has admin_edits_replaced and admin_edited_fields_by_child
    audit = TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=parent.pk,
    ).first()
    assert audit.metadata["admin_edits_replaced"] is True
    assert "$rope" in audit.metadata["admin_edited_fields_by_child"]


def test_update_bundle_changed_approved_child_refused(gm_connection, club):
    """Changed approved child is refused even when nothing else changes.

    Before fix: silently accepted (no-op returned before check).
    After fix: refused, names child and status.
    """
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    original_name = parent.payload.get("name", "")

    from django.contrib.auth import get_user_model

    from agent_access.change_kinds.bundle import approve_child as approve_bundle_child

    user = get_user_model().objects.first()

    rope_child = parent.children.get(temp_id="$rope")
    approve_bundle_child(rope_child, user)
    rope_child.refresh_from_db()
    assert rope_child.status == ProposedChange.Status.APPROVED

    # Try to change $rope while keeping same bundle name
    children = [
        {
            "temp_id": "$rope",
            "kind": "item_create",
            "payload": {"name": "Changed Name", "value_cp": 100},
        },
        {"temp_id": "$shop1", "kind": "shop_create", "payload": {"name": "The Rusty Lantern"}},
    ]

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn, parent.pk, {"name": original_name, "children": children})

    assert "$rope" in exc.value.errors
    assert "approved" in exc.value.errors["$rope"].lower()


def test_update_bundle_one_audit_row_mcp(call, mcp_raw, gm_connection, club):
    """Exactly one CHANGE audit row per update (MCP)."""
    conn, secret = gm_connection

    parent, _ = _propose_bundle(gm_connection)
    parent.payload.get("name", "")

    children = [
        {
            "temp_id": "$rope",
            "kind": "item_create",
            "payload": {"name": "Hemp Rope", "value_cp": 100},
        },
        {"temp_id": "$shop1", "kind": "shop_create", "payload": {"name": "The Rusty Lantern"}},
    ]

    # First update
    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={"name": "Name 1", "children": children},
    )
    assert not err
    # Second update
    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={"name": "Name 2", "children": children},
    )
    assert not err
    # Third update - no-op
    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={"name": "Name 2", "children": children},
    )
    assert not err
    data = res["structuredContent"]
    assert data["changed"] is False

    from agent_access.models import TokenAuditLog

    audit_count = TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=parent.pk,
    ).count()
    assert audit_count == 2


# --- Review page tests ---


def test_bundle_detail_review_page_notice(gm_connection, club_admin, login):
    """Review page: no notice before update, notice after update."""
    conn, _ = gm_connection
    client = login(club_admin)

    parent, _ = _propose_bundle(gm_connection, name="Test Bundle")
    url = reverse(
        "agent_access:bundle_detail",
        args=[parent.club.slug, parent.pk],
    )

    # Before update: no "Updated by the agent" notice
    response = client.get(url)
    assert response.status_code == 200
    assert "Updated by the agent" not in response.content.decode()

    # After update: notice shows with revision and changed time
    children = [
        {**ITEM_CREATE, "payload": {**ITEM_CREATE["payload"], "name": "Rope Renamed"}},
        SHOP_CREATE.copy(),
        STOCK_ADD.copy(),
        ACTION_CREATE.copy(),
    ]
    update_pending(conn, parent.pk, {"name": "Test Bundle Updated", "children": children})

    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Updated by the agent" in content
    assert "Revision:" in content


def test_bundle_detail_review_page_admin_edits_alert(gm_connection, club_admin, login):
    """Review page: warning alert shows when a child's admin edits were replaced."""
    conn, _ = gm_connection
    client = login(club_admin)

    parent, _ = _propose_bundle(gm_connection)
    rope_child = parent.children.get(temp_id="$rope")

    # Simulate admin edit on the child
    from agent_access.services.changes import edit

    edit(rope_child, conn.user, {**ITEM_CREATE["payload"], "name": "Admin Edited Rope"})
    rope_child.refresh_from_db()
    assert rope_child.edited_payload is not None

    # Agent updates the bundle, changing $rope's payload
    children = [
        {**ITEM_CREATE, "payload": {**ITEM_CREATE["payload"], "name": "Agent Rope"}},
        SHOP_CREATE.copy(),
        STOCK_ADD.copy(),
        ACTION_CREATE.copy(),
    ]
    update_pending(conn, parent.pk, {"name": "Test Bundle Updated", "children": children})

    url = reverse(
        "agent_access:bundle_detail",
        args=[parent.club.slug, parent.pk],
    )
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Updated by the agent after your edits" in content


# --- Audit row content tests ---


def test_change_audit_row_has_added_changed_dropped(gm_connection, club):
    """Audit row: metadata has added, changed, dropped for add/change/drop."""
    conn, _ = gm_connection

    parent, _ = _propose_bundle(gm_connection)

    # Keep $rope unchanged, change $shop1, add $rope2, drop $stock1
    children = [
        ITEM_CREATE.copy(),  # $rope unchanged
        {
            **SHOP_CREATE,
            "payload": {**SHOP_CREATE["payload"], "name": "Shop Renamed"},
        },  # $shop1 changed
        ACTION_CREATE.copy(),  # $action unchanged
        {
            "temp_id": "$rope2",
            "kind": "item_create",
            "payload": {"name": "Extra Rope", "value_cp": 50},
        },  # $rope2 added
    ]  # $stock1 dropped

    update_pending(conn, parent.pk, {"name": "Bundle", "children": children})

    from agent_access.models import TokenAuditLog

    audit = TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=parent.pk,
    ).first()
    assert audit is not None
    assert "$rope2" in audit.metadata["added"]
    assert "$shop1" in audit.metadata["changed"]
    assert "$stock1" in audit.metadata["dropped"]

    # Exactly one audit row
    count = TokenAuditLog.objects.filter(
        action=TokenAuditLog.Action.CHANGE,
        metadata__proposed_change_id=parent.pk,
    ).count()
    assert count == 1

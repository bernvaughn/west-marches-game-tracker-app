"""Tests for the bundle change kind and the propose_bundle MCP tool.

A bundle is one parent proposal whose children (items and at most one
downtime action) are approved, rejected or undone together. Children link by
temp id (``$rope``) and must be in dependency order.
"""

import pytest
from django.urls import reverse

from agent_access.change_kinds import ChangeInvalid, ChangeNotApplicable
from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.bundle import approve_child as bundle_approve_child
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, reject, undo
from agent_access.services.pending import PendingCapExceeded
from downtime.models import DowntimeAction, DowntimeResult
from items.models import Item
from ledger.models import LedgerEntry, LedgerLine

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


@pytest.fixture
def call_view(client):
    """Call a Django view directly for approve/undo."""

    def _call(user, view_name, club_slug, pk, data=None, method="post", child_pk=None):
        client.force_login(user)
        kwargs = {"club_slug": club_slug, "pk": pk}
        if child_pk is not None:
            kwargs["child_pk"] = child_pk
        url = reverse(f"agent_access:{view_name}", kwargs=kwargs)
        if method == "post":
            return client.post(url, data or {})
        return client.get(url)

    return _call


def _bundle_children():
    """A container item referencing $rope, and an action referencing $box."""
    return [
        {
            "temp_id": "$rope",
            "kind": "item_create",
            "payload": {"name": "Hemp Rope", "value_cp": 100},
        },
        {
            "temp_id": "$box",
            "kind": "item_create",
            "payload": {
                "name": "Mystery Box",
                "is_container": True,
                "slots": [
                    {
                        "chance_pct": 100,
                        "options": [{"item_ref": "$rope", "qty_min": 1, "qty_max": 2, "weight": 3}],
                    }
                ],
            },
        },
        {
            "temp_id": "$action",
            "kind": "downtime_action_create",
            "payload": {
                "name": "Open a box",
                "entries": [
                    {"label": "Box contents", "items": [{"item_ref": "$box", "quantity": 1}]}
                ],
            },
        },
    ]


def _propose_bundle(gm_connection, children=None, name="Test bundle", key=None):
    conn, _ = gm_connection
    return propose_bundle_svc(conn, children or _bundle_children(), name=name, idempotency_key=key)


# =============================================================================
# Propose: temp ids resolve, nothing real is written
# =============================================================================


def test_propose_writes_nothing_real(gm_connection, club):
    """Proposing a bundle creates parent + child rows but no Item or action."""
    conn, _ = gm_connection
    before_items = Item.objects.for_club(club).count()
    before_actions = DowntimeAction.objects.for_club(club).count()
    change, created = _propose_bundle(gm_connection)

    assert created is True
    assert change.kind == "bundle"
    assert change.status == ProposedChange.Status.PENDING
    assert change.parent_id is None
    assert change.temp_id == ""
    assert change.payload["name"] == "Test bundle"
    assert change.before == {}
    assert len(change.payload["children"]) == 3
    assert Item.objects.for_club(club).count() == before_items
    assert DowntimeAction.objects.for_club(club).count() == before_actions

    children = change.children.order_by("id")
    assert [c.temp_id for c in children] == ["$rope", "$box", "$action"]
    assert [c.kind for c in children] == [
        "item_create",
        "item_create",
        "downtime_action_create",
    ]
    for child in children:
        assert child.parent_id == change.pk
        assert child.status == ProposedChange.Status.PENDING
        assert child.target_id is None


def test_temp_ids_resolve_on_approve(call_view, gm_connection, club, club_admin):
    """Approving the bundle resolves item_refs to real ids in order."""
    _, secret = gm_connection
    change, created = _propose_bundle(gm_connection)
    assert created

    resp = call_view(club_admin, "bundle_approve", club.slug, change.pk)
    assert resp.status_code == 302

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    applied = change.applied["children"]
    rope_id = applied["$rope"]["id"]
    box_id = applied["$box"]["id"]
    action_id = applied["$action"]["id"]
    assert applied["$rope"]["kind"] == "item_create"
    assert applied["$box"]["kind"] == "item_create"
    assert applied["$action"]["kind"] == "downtime_action_create"

    rope = Item.objects.get(pk=rope_id)
    assert rope.name == "Hemp Rope"
    box = Item.objects.get(pk=box_id)
    assert box.name == "Mystery Box"
    assert box.is_container
    slot_option = box.slots.first().options.first()
    assert slot_option.item_id == rope_id

    action = DowntimeAction.objects.get(pk=action_id)
    assert action.name == "Open a box"
    entry_item = action.entries.first().items.first()
    assert entry_item.item_id == box_id

    for child in change.children.order_by("id"):
        assert child.status == ProposedChange.Status.APPROVED
        assert child.target_id is not None


# =============================================================================
# Propose: refused inputs
# =============================================================================


def test_propose_forward_ref_refused(gm_connection, club):
    """A ref to a later child is refused."""
    children = [
        {
            "temp_id": "$box",
            "kind": "item_create",
            "payload": {
                "name": "Box",
                "is_container": True,
                "slots": [
                    {
                        "chance_pct": 100,
                        "options": [{"item_ref": "$rope", "qty_min": 1, "qty_max": 1, "weight": 1}],
                    }
                ],
            },
        },
        {"temp_id": "$rope", "kind": "item_create", "payload": {"name": "Rope"}},
    ]
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(gm_connection[0], children)
    assert "Forward ref" in str(exc.value)
    assert Item.objects.for_club(club).count() == 0


def test_propose_unknown_temp_id_refused(gm_connection, club):
    """A ref to an unknown temp id is refused."""
    children = [
        {
            "temp_id": "$box",
            "kind": "item_create",
            "payload": {
                "name": "Box",
                "is_container": True,
                "slots": [
                    {
                        "chance_pct": 100,
                        "options": [
                            {"item_ref": "$missing", "qty_min": 1, "qty_max": 1, "weight": 1}
                        ],
                    }
                ],
            },
        },
    ]
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(gm_connection[0], children)
    assert "Unknown temp id" in str(exc.value)
    assert "$box" in str(exc.value)


def test_propose_duplicate_temp_id_refused(gm_connection, club):
    """Duplicate temp ids are refused."""
    children = [
        {"temp_id": "$rope", "kind": "item_create", "payload": {"name": "Rope"}},
        {"temp_id": "$rope", "kind": "item_create", "payload": {"name": "Rope 2"}},
    ]
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(gm_connection[0], children)
    assert "duplicate temp id" in str(exc.value)


def test_propose_invalid_temp_id_message(gm_connection, club):
    """The temp id error message shows the literal regex bound, not a tuple."""
    children = [{"temp_id": "Rope", "kind": "item_create", "payload": {"name": "Rope"}}]
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(gm_connection[0], children)
    assert "{0,38}" in str(exc.value)
    assert "(0, 38)" not in str(exc.value)


def test_propose_disallowed_kind_refused(gm_connection, club):
    """Update/retire kinds are refused in a bundle."""
    children = [
        {"temp_id": "$rope", "kind": "item_update", "payload": {"name": "Rope"}},
    ]
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(gm_connection[0], children)
    assert "not allowed in a bundle" in str(exc.value)


def test_propose_empty_bundle_refused(gm_connection, club):
    """An empty bundle is refused."""
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(gm_connection[0], [])
    assert "1 or more children" in str(exc.value)


def test_propose_over_max_children_refused(gm_connection, club):
    """More than MAX_BUNDLE_CHILDREN children is refused."""
    from agent_access.mcp.limits import MAX_BUNDLE_CHILDREN

    children = [
        {"temp_id": f"$item{i}", "kind": "item_create", "payload": {"name": f"Item {i}"}}
        for i in range(MAX_BUNDLE_CHILDREN + 1)
    ]
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(gm_connection[0], children)
    assert f"maximum of {MAX_BUNDLE_CHILDREN}" in str(exc.value)


def test_propose_bad_child_field_names_child(gm_connection, club):
    """A bad field in a child payload names the child."""
    children = [
        {
            "temp_id": "$rope",
            "kind": "item_create",
            "payload": {"name": "Rope", "bogus": 1},
        }
    ]
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(gm_connection[0], children)
    assert "$rope" in str(exc.value)
    assert "bogus" in str(exc.value)


def test_propose_duplicate_sibling_names_refused(gm_connection, club):
    """Two children proposing the same item name clash."""
    children = [
        {"temp_id": "$a", "kind": "item_create", "payload": {"name": "Rope"}},
        {"temp_id": "$b", "kind": "item_create", "payload": {"name": "ROPE"}},
    ]
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(gm_connection[0], children)
    assert "$b" in str(exc.value)
    assert Item.objects.for_club(club).count() == 0


# =============================================================================
# Approve: all or nothing
# =============================================================================


def test_approve_all_or_nothing(call_view, gm_connection, club, club_admin):
    """Forcing the last child to fail leaves nothing: parent and children pending."""

    def boom(change, actor):
        raise ChangeInvalid("boom from the action")

    change, _ = _propose_bundle(gm_connection)
    kind = get_kind("downtime_action_create")
    original = kind.apply
    object.__setattr__(kind, "apply", boom)
    try:
        with pytest.raises(ChangeInvalid, match="boom from the action"):
            approve(change, club_admin)
    finally:
        object.__setattr__(kind, "apply", original)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert Item.objects.for_club(club).count() == 0
    assert DowntimeAction.objects.for_club(club).count() == 0
    for child in change.children.all():
        assert child.status == ProposedChange.Status.PENDING
        assert child.target_id is None


# =============================================================================
# Reject
# =============================================================================


def test_reject_creates_nothing(call_view, gm_connection, club, club_admin):
    """Rejecting a pending bundle rejects parent + pending children, creates nothing."""
    change, _ = _propose_bundle(gm_connection)
    reject(change, club_admin, reason="Not today.")

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REJECTED
    assert change.decision_note == "Not today."
    for child in change.children.all():
        assert child.status == ProposedChange.Status.REJECTED
        assert child.rejected_by == club_admin
        assert child.decision_note == "Not today."
    assert Item.objects.for_club(club).count() == 0
    assert DowntimeAction.objects.for_club(club).count() == 0


def test_reject_keeps_approved_alone_items(call_view, gm_connection, club, club_admin):
    """Items approved alone survive a later bundle reject; only pending children are rejected."""
    children = [
        {"temp_id": "$rope", "kind": "item_create", "payload": {"name": "Rope"}},
        {"temp_id": "$box", "kind": "item_create", "payload": {"name": "Box"}},
    ]
    change, _ = propose_bundle_svc(gm_connection[0], children)
    bundle_approve_child(change.children.get(temp_id="$rope"), club_admin)

    assert Item.objects.filter(name="Rope").exists()
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING

    reject(change, club_admin, reason="Partial.")
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REJECTED
    rope_child = change.children.get(temp_id="$rope")
    box_child = change.children.get(temp_id="$box")
    assert rope_child.status == ProposedChange.Status.APPROVED
    assert box_child.status == ProposedChange.Status.REJECTED
    assert Item.objects.filter(name="Rope").exists()  # approved alone survives
    assert not Item.objects.filter(name="Box").exists()


# =============================================================================
# One item alone / waiting
# =============================================================================


def test_one_item_approved_alone(call_view, gm_connection, club, club_admin):
    """Approving one item creates it; the bundle stays pending and the action waits."""
    children = [
        {"temp_id": "$rope", "kind": "item_create", "payload": {"name": "Rope"}},
        {"temp_id": "$box", "kind": "item_create", "payload": {"name": "Mystery Box"}},
        {
            "temp_id": "$action",
            "kind": "downtime_action_create",
            "payload": {
                "name": "Open box",
                "entries": [{"label": "Contents", "items": [{"item_ref": "$box", "quantity": 1}]}],
            },
        },
    ]
    change, _ = propose_bundle_svc(gm_connection[0], children)
    rope_child = change.children.get(temp_id="$rope")
    box_child = change.children.get(temp_id="$box")
    action_child = change.children.get(temp_id="$action")

    bundle_approve_child(rope_child, club_admin)
    assert Item.objects.filter(name="Rope").exists()
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert not DowntimeAction.objects.for_club(club).exists()

    # The action child waits for the not-yet-approved box and names it.
    with pytest.raises(ChangeNotApplicable) as exc:
        bundle_approve_child(action_child, club_admin)
    assert "Waiting for: Mystery Box" in str(exc.value)

    # Approving the box alone does not close the parent: the action is still pending.
    bundle_approve_child(box_child, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING

    # The action's refs are all approved now, so it applies and closes the parent.
    bundle_approve_child(action_child, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert DowntimeAction.objects.filter(name="Open box").exists()


def test_approve_all_after_one_item_applies_only_the_rest(
    call_view, gm_connection, club, club_admin
):
    """Parent approve-all after one item was approved alone only applies the rest."""
    children = [
        {"temp_id": "$rope", "kind": "item_create", "payload": {"name": "Rope"}},
        {"temp_id": "$box", "kind": "item_create", "payload": {"name": "Box"}},
    ]
    change, _ = propose_bundle_svc(gm_connection[0], children)
    bundle_approve_child(change.children.get(temp_id="$rope"), club_admin)

    resp = call_view(club_admin, "bundle_approve", club.slug, change.pk)
    assert resp.status_code == 302

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert Item.objects.filter(name="Rope").exists()
    assert Item.objects.filter(name="Box").exists()
    applied = change.applied["children"]
    assert set(applied) == {"$rope", "$box"}


# =============================================================================
# Undo
# =============================================================================


def test_undo_reverses_in_reverse_order(call_view, gm_connection, club, club_admin):
    """Undo deletes the action first, then the items, then reverses the bundle."""
    change, _ = _propose_bundle(gm_connection)
    change = approve(change, club_admin)
    rope_id = change.applied["children"]["$rope"]["id"]
    box_id = change.applied["children"]["$box"]["id"]
    action_id = change.applied["children"]["$action"]["id"]

    undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert not Item.objects.filter(pk__in=[rope_id, box_id]).exists()
    assert not DowntimeAction.objects.filter(pk=action_id).exists()
    for child in change.children.all():
        assert child.status == ProposedChange.Status.REVERSED


def test_undo_refuses_after_editing_an_item(call_view, gm_connection, club, club_admin, client):
    """Undo refuses (naming the child) if an item was edited after creation."""
    change, _ = _propose_bundle(gm_connection)
    change = approve(change, club_admin)
    rope_id = change.applied["children"]["$rope"]["id"]
    Item.objects.filter(pk=rope_id).update(name="Edited Rope")

    resp = call_view(club_admin, "bundle_undo", club.slug, change.pk)
    assert resp.status_code == 302
    detail = client.get(resp.url)
    assert "Hemp Rope: The item was edited after it was created" in detail.content.decode()

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED  # nothing changed
    assert Item.objects.filter(pk=rope_id).exists()


def test_undo_refuses_after_using_the_action(
    call_view, gm_connection, club, club_admin, character, client
):
    """Undo refuses (naming the child) if the action was used (DowntimeResult)."""
    change, _ = _propose_bundle(gm_connection)
    change = approve(change, club_admin)
    action_id = change.applied["children"]["$action"]["id"]
    action = DowntimeAction.objects.get(pk=action_id)
    entry = action.entries.first()
    DowntimeResult.objects.create(character=character, action=action, entry=entry)

    resp = call_view(club_admin, "bundle_undo", club.slug, change.pk)
    assert resp.status_code == 302
    detail = client.get(resp.url)
    assert "Open a box: The action was used since it was created" in detail.content.decode()

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED  # nothing changed
    assert DowntimeAction.objects.filter(pk=action_id).exists()


def test_undo_refuses_after_item_held_in_ledger(
    call_view, gm_connection, club, club_admin, character, client
):
    """Undo refuses (naming the child) if an item is held in the ledger."""
    children = [
        {"temp_id": "$rope", "kind": "item_create", "payload": {"name": "Rope"}},
        {"temp_id": "$box", "kind": "item_create", "payload": {"name": "Box"}},
    ]
    change, _ = propose_bundle_svc(gm_connection[0], children)
    change = approve(change, club_admin)
    box_id = change.applied["children"]["$box"]["id"]

    entry = LedgerEntry.objects.create(
        club=club, character=character, note="Held box", created_by=club_admin
    )
    LedgerLine.objects.create(entry=entry, item_id=box_id, quantity=1)

    resp = call_view(club_admin, "bundle_undo", club.slug, change.pk)
    assert resp.status_code == 302
    detail = client.get(resp.url)
    assert "Box: The item is referenced and cannot be deleted" in detail.content.decode()

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED  # nothing changed
    assert Item.objects.filter(pk=box_id).exists()


# =============================================================================
# Generic services refuse a child
# =============================================================================


def test_generic_services_refuse_a_child(gm_connection, club_admin):
    """approve/reject/undo on a child row refuse via the generic services."""
    change, _ = _propose_bundle(gm_connection)
    child = change.children.get(temp_id="$rope")
    for fn in (approve, reject, undo):
        with pytest.raises(ChangeNotApplicable):
            fn(child, club_admin)


# =============================================================================
# Pending cap and idempotency
# =============================================================================


def test_bundle_pending_cap_20(gm_connection):
    """Cap at 20 pending bundles per connection."""
    conn, _ = gm_connection
    for i in range(20):
        change, created = propose_bundle_svc(
            conn,
            [{"temp_id": f"$item{i}", "kind": "item_create", "payload": {"name": f"Item {i}"}}],
            name=f"Bundle {i}",
            idempotency_key=f"cap-key-{i}",
        )
        assert created is True
    with pytest.raises(PendingCapExceeded):
        propose_bundle_svc(
            conn,
            [{"temp_id": "$extra", "kind": "item_create", "payload": {"name": "Extra"}}],
            name="Bundle 21",
            idempotency_key="cap-key-21",
        )


def test_bundle_idempotency_key_replay(gm_connection):
    """Replaying the same idempotency key returns the same bundle, created: false."""
    conn, _ = gm_connection
    children = [{"temp_id": "$rope", "kind": "item_create", "payload": {"name": "Rope"}}]
    a, created_a = propose_bundle_svc(conn, children, name="Bundle", idempotency_key="k1")
    assert created_a is True
    b, created_b = propose_bundle_svc(conn, children, name="Bundle", idempotency_key="k1")
    assert created_b is False
    assert b.pk == a.pk
    assert b.children.count() == a.children.count()


# =============================================================================
# MCP tool
# =============================================================================


def test_mcp_propose_bundle(call, gm_connection, club):
    """propose_bundle through the MCP fixture returns children with temp ids."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_bundle",
        name="Adventuring kit",
        items=[
            {
                "temp_id": "$rope",
                "name": "Hemp Rope",
                "value_cp": 100,
            },
            {
                "temp_id": "$box",
                "name": "Mystery Box",
                "is_container": True,
                "slots": [
                    {
                        "chance_pct": 100,
                        "options": [{"item_ref": "$rope", "qty_min": 1, "qty_max": 1, "weight": 1}],
                    }
                ],
            },
        ],
        action={
            "temp_id": "$action",
            "name": "Open a box",
            "entries": [{"label": "Box contents", "items": [{"item_ref": "$box", "quantity": 1}]}],
        },
    )
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert data["kind"] == "bundle"
    assert data["status"] == "pending"
    assert data["review_url"]
    assert [c["temp_id"] for c in data["children"]] == ["$rope", "$box", "$action"]
    assert Item.objects.for_club(club).count() == 0
    assert DowntimeAction.objects.for_club(club).count() == 0


def test_mcp_propose_bundle_empty_refused(call, gm_connection):
    """propose_bundle with no children is refused."""
    _, secret = gm_connection
    err, res = call(secret, "propose_bundle")
    assert err
    assert "1 or more children" in res["content"][0]["text"]


def test_mcp_propose_bundle_idempotency(call, gm_connection):
    """Idempotency key replay returns created: false."""
    _, secret = gm_connection
    args = dict(
        name="Bundle",
        items=[{"temp_id": "$rope", "name": "Rope"}],
        idempotency_key="kb1",
    )
    _, a = call(secret, "propose_bundle", **args)
    _, b = call(secret, "propose_bundle", **args)
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )


def test_mcp_list_proposed_changes_shows_bundle_children(
    call, call_view, gm_connection, club, club_admin
):
    """list_proposed_changes shows the bundle with children; created ids after approval."""
    _, secret = gm_connection
    _, res = call(
        secret,
        "propose_bundle",
        name="Kit",
        items=[{"temp_id": "$rope", "name": "Rope"}],
        idempotency_key="kl1",
    )
    change_id = res["structuredContent"]["proposed_change_id"]

    _, listed = call(secret, "list_proposed_changes", status="all")
    bundles = [c for c in listed["structuredContent"]["proposed_changes"] if c["kind"] == "bundle"]
    assert bundles
    assert bundles[0]["children"][0]["temp_id"] == "$rope"
    assert bundles[0]["children"][0]["created_id"] is None

    resp = call_view(club_admin, "bundle_approve", club.slug, change_id)
    assert resp.status_code == 302

    _, listed = call(secret, "list_proposed_changes", status="all")
    bundles = [c for c in listed["structuredContent"]["proposed_changes"] if c["kind"] == "bundle"]
    assert bundles[0]["children"][0]["created_id"] is not None


def test_mcp_audit_rows(call, call_view, gm_connection, club, club_admin):
    """Audit rows are written for propose, approve, reject, undo."""
    from agent_access.models import TokenAuditLog

    _, secret = gm_connection
    _, res = call(
        secret,
        "propose_bundle",
        items=[{"temp_id": "$rope", "name": "Rope"}],
        idempotency_key="ka1",
    )
    change_id = res["structuredContent"]["proposed_change_id"]
    connection = gm_connection[0]

    assert TokenAuditLog.objects.filter(
        connection=connection,
        action=TokenAuditLog.Action.PROPOSE,
        metadata__proposed_change_id=change_id,
    ).exists()

    call_view(club_admin, "bundle_approve", club.slug, change_id)
    assert (
        TokenAuditLog.objects.filter(
            connection=connection,
            action=TokenAuditLog.Action.APPROVE,
            metadata__proposed_change_id=change_id,
        ).count()
        >= 1
    )  # parent + child

    call_view(club_admin, "bundle_undo", club.slug, change_id)
    assert TokenAuditLog.objects.filter(
        connection=connection,
        action=TokenAuditLog.Action.UNDO,
        metadata__proposed_change_id=change_id,
    ).exists()

    # Propose a second bundle and reject it.
    _, res2 = call(
        secret,
        "propose_bundle",
        items=[{"temp_id": "$rope", "name": "Rope"}],
        idempotency_key="ka2",
    )
    call_view(
        club_admin,
        "bundle_reject",
        club.slug,
        res2["structuredContent"]["proposed_change_id"],
        data={"reason": "no"},
    )
    assert TokenAuditLog.objects.filter(
        connection=connection,
        action=TokenAuditLog.Action.REJECT,
        metadata__proposed_change_id=res2["structuredContent"]["proposed_change_id"],
    ).exists()


# =============================================================================
# Views
# =============================================================================


def test_bundle_detail_admin_only(call_view, gm_connection, club, club_admin, game_master):
    """Game master gets 403 on bundle actions; admin gets 200 on detail."""
    change, _ = _propose_bundle(gm_connection)

    resp = call_view(game_master, "bundle_approve", club.slug, change.pk)
    assert resp.status_code == 403

    resp = call_view(club_admin, "bundle_detail", club.slug, change.pk, method="get")
    assert resp.status_code == 200


def test_bundle_detail_other_club_404(call_view, gm_connection, club, other_club):
    """A club admin of another club gets 404 on the bundle page."""
    from accounts.models import Membership, User

    user = User.objects.create_user(
        "other-admin@example.com", password="pw", display_name="Other Admin"
    )
    Membership.objects.create(user=user, club=other_club, is_club_admin=True)

    change, _ = _propose_bundle(gm_connection)
    resp = call_view(user, "bundle_detail", other_club.slug, change.pk, method="get")
    assert resp.status_code == 404


def test_bundle_detail_renders_states(call_view, gm_connection, club, club_admin, client):
    """Detail page renders pending and approved states."""
    change, _ = _propose_bundle(gm_connection)

    client.force_login(club_admin)
    url = reverse("agent_access:bundle_detail", kwargs={"club_slug": club.slug, "pk": change.pk})
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "$rope" in content
    assert "$box" in content
    assert "$action" in content
    assert "Pending" in content

    # Each child card shows its own status text (all pending at first).
    for temp_id in ("$rope", "$box", "$action"):
        assert temp_id in content
    assert content.count("Pending") >= 3

    # Approve just the rope child: its card flips to Approved, the others stay Pending.
    rope_child = change.children.get(temp_id="$rope")
    resp = call_view(
        club_admin, "bundle_child_approve", club.slug, change.pk, child_pk=rope_child.pk
    )
    assert resp.status_code == 302
    resp = client.get(url)
    content = resp.content.decode()
    # The approved rope card shows Approved; box and action are still pending.
    assert "Approved" in content
    assert content.count("Pending") >= 2

    call_view(club_admin, "bundle_approve", club.slug, change.pk)
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Approved" in content


def test_generic_change_detail_redirects_to_bundle(
    call_view, gm_connection, club, club_admin, client
):
    """Generic change detail redirects a bundle and its children to the bundle page."""
    change, _ = _propose_bundle(gm_connection)
    child = change.children.get(temp_id="$rope")

    client.force_login(club_admin)
    resp = client.get(
        reverse("agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change.pk})
    )
    assert resp.status_code == 302
    assert (
        reverse("agent_access:bundle_detail", kwargs={"club_slug": club.slug, "pk": change.pk})
        in resp.url
    )

    resp = client.get(
        reverse("agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": child.pk})
    )
    assert resp.status_code == 302
    assert (
        reverse("agent_access:bundle_detail", kwargs={"club_slug": club.slug, "pk": change.pk})
        in resp.url
    )


def test_bundle_name_defaults(call_view, gm_connection, club):
    """A blank bundle name defaults to 'Bundle: <first child's name>'."""
    conn, _ = gm_connection
    children = [
        {"temp_id": "$rope", "kind": "item_create", "payload": {"name": "Hemp Rope"}},
    ]
    change, _ = propose_bundle_svc(conn, children, name="")
    assert change.payload["name"] == "Bundle: Hemp Rope"


# =============================================================================
# Coin range in bundles
# =============================================================================


def test_bundle_item_with_coin_range_approves(call_view, gm_connection, club, club_admin):
    """Item child with coin range creates the item with range on approve."""
    conn, _ = gm_connection
    children = [
        {
            "temp_id": "$bag",
            "kind": "item_create",
            "payload": {
                "name": "Coin Bag",
                "is_container": True,
                "coins_min_cp": 100,
                "coins_max_cp": 500,
                "coins_round_cp": 50,
            },
        },
    ]
    change, _ = propose_bundle_svc(conn, children)

    resp = call_view(club_admin, "bundle_approve", club.slug, change.pk)
    assert resp.status_code == 302

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    bag_id = change.applied["children"]["$bag"]["id"]
    bag = Item.objects.get(pk=bag_id)
    assert bag.coins_min_cp == 100
    assert bag.coins_max_cp == 500
    assert bag.coins_round_cp == 50


def test_bundle_invalid_coin_range_reports_temp_id(gm_connection, club):
    """Invalid coin range in bundle reports the temp id with field."""
    conn, _ = gm_connection
    children = [
        {
            "temp_id": "$bag",
            "kind": "item_create",
            "payload": {
                "name": "Coin Bag",
                "is_container": True,
                "coins_min_cp": 500,
                "coins_max_cp": 100,  # min > max
            },
        },
    ]
    try:
        propose_bundle_svc(conn, children)
        raise AssertionError("Should have raised ChangeInvalid")
    except ChangeInvalid as exc:
        assert exc.errors is not None
        # Error should be keyed with the temp id
        assert "$bag.coins_max_cp" in exc.errors

"""Tests for rotations in bundles (A39 part 2).

A bundle can hold a rotation_create child that names its shops by shop_ref, so
the rotation waits for those shops. Order: items, shops, stock, rotation,
action, quest. At most one rotation per bundle.
"""

from datetime import date

import pytest
from django.urls import reverse

from agent_access.change_kinds import ChangeInvalid, ChangeNotApplicable
from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.bundle import approve_child as bundle_approve_child
from agent_access.change_kinds.bundle import flat_to_children
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, reject, undo
from items.models import Item
from shops.models import Rotation, Shop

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


def _propose_bundle(gm_connection, children=None, name="Test bundle", key=None):
    conn, _ = gm_connection
    return propose_bundle_svc(conn, children or [], name=name, idempotency_key=key)


# =============================================================================
# Flat to children conversion
# =============================================================================


def test_flat_to_children_rotation():
    """A flat rotation becomes a rotation_create child after stock."""
    rotation = {
        "temp_id": "$rotation",
        "name": "Summer",
        "start_date": "2026-06-01",
        "shops": [{"shop_ref": "$shop1"}],
    }
    children = flat_to_children(
        {
            "shops": [{"temp_id": "$shop1", "name": "Shop"}],
            "rotation": rotation,
            "action": {"temp_id": "$action", "name": "Act"},
        }
    )
    assert [c["temp_id"] for c in children] == ["$shop1", "$rotation", "$action"]
    assert [c["kind"] for c in children] == [
        "shop_create",
        "rotation_create",
        "downtime_action_create",
    ]
    assert children[1]["payload"]["name"] == "Summer"
    assert children[1]["payload"]["shops"] == [{"shop_ref": "$shop1"}]


def test_flat_to_children_rotation_default_temp_id():
    """A flat rotation without temp_id defaults to $rotation."""
    children = flat_to_children(
        {"rotation": {"name": "R", "start_date": "2026-06-01", "shops": [{"shop_id": 1}]}}
    )
    assert children[0]["temp_id"] == "$rotation"
    assert children[0]["kind"] == "rotation_create"


def test_flat_to_children_full_order():
    """Order: items, shops, stock, rotation, action, quest."""
    children = flat_to_children(
        {
            "items": [{"temp_id": "$item1", "name": "Item"}],
            "shops": [{"temp_id": "$shop1", "name": "Shop"}],
            "stock": [
                {
                    "temp_id": "$stock1",
                    "shop_ref": "$shop1",
                    "lines": [{"action": "add", "item_ref": "$item1"}],
                }
            ],
            "rotation": {
                "temp_id": "$rotation",
                "name": "Rot",
                "start_date": "2026-06-01",
                "shops": [{"shop_ref": "$shop1"}],
            },
            "action": {"temp_id": "$action", "name": "Act"},
            "quest": {"temp_id": "$quest", "name": "Q", "start_date": "2026-06-01"},
        }
    )
    assert [c["temp_id"] for c in children] == [
        "$item1",
        "$shop1",
        "$stock1",
        "$rotation",
        "$action",
        "$quest",
    ]
    assert [c["kind"] for c in children] == [
        "item_create",
        "shop_create",
        "shop_stock_update",
        "rotation_create",
        "downtime_action_create",
        "quest_create",
    ]


# =============================================================================
# Propose: happy path - shops + rotation approved together
# =============================================================================


def test_approve_all_shops_and_rotation(call_view, gm_connection, club, club_admin):
    """Shops and a rotation holding them by shop_ref approve together."""
    conn, _ = gm_connection
    today = date.today().isoformat()
    children = [
        {
            "temp_id": "$shop1",
            "kind": "shop_create",
            "payload": {"name": "Rope Shop", "sell_percent": 100, "buy_percent": 50},
        },
        {
            "temp_id": "$rotation",
            "kind": "rotation_create",
            "payload": {
                "name": "Summer rotation",
                "start_date": today,
                "shops": [{"shop_ref": "$shop1"}],
            },
        },
    ]
    change, _ = _propose_bundle(gm_connection, children)
    change = approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    applied = change.applied["children"]
    shop_id = applied["$shop1"]["id"]

    rotation = Rotation.objects.for_club(club).get(name="Summer rotation")
    assert rotation.open_date.isoformat() == today
    assert rotation.close_date is None
    assert rotation.shops.filter(pk=shop_id).exists()

    # The shop shows on the street/agenda while the rotation is open.
    from shops.services._core import is_open

    shop = Shop.objects.get(pk=shop_id)
    assert is_open(shop, date.today())


# =============================================================================
# Child approve: rotation waits for its shops
# =============================================================================


def test_rotation_waits_for_shops(call_view, gm_connection, club, club_admin):
    """A rotation child waits for its shops until they are approved."""
    conn, _ = gm_connection
    today = date.today().isoformat()
    children = [
        {
            "temp_id": "$shop1",
            "kind": "shop_create",
            "payload": {"name": "Rope Shop"},
        },
        {
            "temp_id": "$rotation",
            "kind": "rotation_create",
            "payload": {
                "name": "Summer rotation",
                "start_date": today,
                "shops": [{"shop_ref": "$shop1"}],
            },
        },
    ]
    change, _ = _propose_bundle(gm_connection, children)
    rotation_child = change.children.get(temp_id="$rotation")
    shop_child = change.children.get(temp_id="$shop1")

    # Rotation waits for the shop.
    with pytest.raises(ChangeNotApplicable) as exc:
        bundle_approve_child(rotation_child, club_admin)
    assert "Waiting for: Rope Shop" in str(exc.value)

    change.refresh_from_db()
    assert not Rotation.objects.for_club(club).exists()

    # Approve the shop alone; rotation still pending, parent stays pending.
    bundle_approve_child(shop_child, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert Shop.objects.filter(name="Rope Shop").exists()
    assert not Rotation.objects.for_club(club).exists()

    # Now the rotation applies.
    bundle_approve_child(rotation_child, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert Rotation.objects.for_club(club).exists()


def test_rotation_with_existing_shop_id_waits_for_nothing(
    call_view, gm_connection, club, club_admin
):
    """A rotation holding existing shops by shop_id waits for nothing."""
    conn, _ = gm_connection
    today = date.today().isoformat()
    shop = Shop.objects.create(club=club, name="Existing Shop")
    children = [
        {
            "temp_id": "$rotation",
            "kind": "rotation_create",
            "payload": {
                "name": "Summer rotation",
                "start_date": today,
                "shops": [{"shop_id": shop.pk}],
            },
        },
    ]
    change, _ = _propose_bundle(gm_connection, children)
    rotation_child = change.children.get(temp_id="$rotation")

    # No shops in this bundle to wait for; applies at once.
    bundle_approve_child(rotation_child, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    rotation = Rotation.objects.for_club(club).get(name="Summer rotation")
    assert rotation.shops.filter(pk=shop.pk).exists()


def test_approve_rotation_alone_after_shops_approved_singly(
    call_view, gm_connection, club, club_admin
):
    """Approve the rotation alone after its shops were approved singly."""
    conn, _ = gm_connection
    today = date.today().isoformat()
    children = [
        {
            "temp_id": "$shop1",
            "kind": "shop_create",
            "payload": {"name": "Rope Shop"},
        },
        {
            "temp_id": "$rotation",
            "kind": "rotation_create",
            "payload": {
                "name": "Summer rotation",
                "start_date": today,
                "shops": [{"shop_ref": "$shop1"}],
            },
        },
    ]
    change, _ = _propose_bundle(gm_connection, children)
    shop_child = change.children.get(temp_id="$shop1")
    rotation_child = change.children.get(temp_id="$rotation")

    bundle_approve_child(shop_child, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert Shop.objects.filter(name="Rope Shop").exists()

    bundle_approve_child(rotation_child, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert Rotation.objects.for_club(club).exists()


# =============================================================================
# Reject: creates nothing
# =============================================================================


def test_reject_creates_no_shop_or_rotation(call_view, gm_connection, club, club_admin):
    """Rejecting a bundle with shops and a rotation creates nothing."""
    conn, _ = gm_connection
    today = date.today().isoformat()
    children = [
        {
            "temp_id": "$shop1",
            "kind": "shop_create",
            "payload": {"name": "Rope Shop"},
        },
        {
            "temp_id": "$rotation",
            "kind": "rotation_create",
            "payload": {
                "name": "Summer rotation",
                "start_date": today,
                "shops": [{"shop_ref": "$shop1"}],
            },
        },
    ]
    change, _ = _propose_bundle(gm_connection, children)
    reject(change, club_admin, reason="Not today.")

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REJECTED
    assert Shop.objects.for_club(club).count() == 0
    assert Rotation.objects.for_club(club).count() == 0


# =============================================================================
# Undo
# =============================================================================


def test_undo_removes_rotation_before_shops(call_view, gm_connection, club, club_admin):
    """Undo reverses the rotation before the shops."""
    conn, _ = gm_connection
    today = date.today().isoformat()
    children = [
        {
            "temp_id": "$shop1",
            "kind": "shop_create",
            "payload": {"name": "Rope Shop"},
        },
        {
            "temp_id": "$rotation",
            "kind": "rotation_create",
            "payload": {
                "name": "Summer rotation",
                "start_date": today,
                "shops": [{"shop_ref": "$shop1"}],
            },
        },
    ]
    change, _ = _propose_bundle(gm_connection, children)
    change = approve(change, club_admin)
    shop_id = change.applied["children"]["$shop1"]["id"]
    rotation_id = Rotation.objects.for_club(club).first().pk

    undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert not Rotation.objects.filter(pk=rotation_id).exists()
    assert not Shop.objects.filter(pk=shop_id).exists()
    for child in change.children.all():
        assert child.status == ProposedChange.Status.REVERSED


def test_undo_refuses_rotation_edited(call_view, gm_connection, club, club_admin, client):
    """Undo refuses if the rotation was edited after approval."""
    conn, _ = gm_connection
    today = date.today().isoformat()
    children = [
        {
            "temp_id": "$shop1",
            "kind": "shop_create",
            "payload": {"name": "Rope Shop"},
        },
        {
            "temp_id": "$rotation",
            "kind": "rotation_create",
            "payload": {
                "name": "Summer rotation",
                "start_date": today,
                "shops": [{"shop_ref": "$shop1"}],
            },
        },
    ]
    change, _ = _propose_bundle(gm_connection, children)
    change = approve(change, club_admin)
    rotation = Rotation.objects.for_club(club).first()
    rotation.name = "Edited Rotation"
    rotation.save()

    resp = call_view(club_admin, "bundle_undo", club.slug, change.pk)
    assert resp.status_code == 302
    detail = client.get(resp.url)
    assert "The rotation was edited after it was created" in detail.content.decode()

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert Rotation.objects.for_club(club).count() == 1


# =============================================================================
# One rotation per bundle
# =============================================================================


def test_two_rotations_refused_in_validate(gm_connection, club):
    """Two rotation children are refused by validate."""
    today = date.today().isoformat()
    children = [
        {
            "temp_id": "$r1",
            "kind": "rotation_create",
            "payload": {"name": "R1", "start_date": today, "shops": [{"shop_id": 1}]},
        },
        {
            "temp_id": "$r2",
            "kind": "rotation_create",
            "payload": {"name": "R2", "start_date": today, "shops": [{"shop_id": 1}]},
        },
    ]
    with pytest.raises(ChangeInvalid, match="at most one rotation"):
        _propose_bundle(gm_connection, children)
    assert Rotation.objects.for_club(club).count() == 0
    assert Shop.objects.for_club(club).count() == 0


def test_two_rotations_refused_in_update_bundle_children(gm_connection, club):
    """Two rotation children are refused by update_bundle_children."""
    from agent_access.change_kinds import ChangeInvalid
    from agent_access.change_kinds.bundle import update_bundle_children

    conn, _ = gm_connection
    today = date.today().isoformat()
    change, _ = _propose_bundle(
        gm_connection,
        [
            {
                "temp_id": "$shop1",
                "kind": "shop_create",
                "payload": {"name": "Rope Shop"},
            },
        ],
    )
    raw = {
        "children": [
            {"temp_id": "$shop1", "kind": "shop_create", "payload": {"name": "Rope Shop"}},
            {
                "temp_id": "$r1",
                "kind": "rotation_create",
                "payload": {"name": "R1", "start_date": today, "shops": [{"shop_ref": "$shop1"}]},
            },
            {
                "temp_id": "$r2",
                "kind": "rotation_create",
                "payload": {"name": "R2", "start_date": today, "shops": [{"shop_ref": "$shop1"}]},
            },
        ],
    }
    try:
        update_bundle_children(conn, change, raw, note="")
        raise AssertionError("Expected ChangeInvalid")
    except ChangeInvalid as exc:
        assert "at most one rotation" in str(exc), str(exc)
    # The bundle still has only the shop child, no rotations.
    assert change.children.filter(kind="rotation_create").count() == 0


# =============================================================================
# Both shop_id and shop_ref refused
# =============================================================================


def test_rotation_both_shop_id_and_shop_ref_refused(gm_connection, club):
    """A rotation child with both shop_id and shop_ref is refused."""
    today = date.today().isoformat()
    children = [
        {
            "temp_id": "$rotation",
            "kind": "rotation_create",
            "payload": {
                "name": "R",
                "start_date": today,
                "shops": [{"shop_id": 1, "shop_ref": "$shop1"}],
            },
        },
    ]
    with pytest.raises(ChangeInvalid, match="both shop_id and shop_ref"):
        _propose_bundle(gm_connection, children)


# =============================================================================
# Validate reports every problem at once
# =============================================================================


def test_validate_reports_every_problem_at_once(gm_connection, club):
    """A bundle with several bad children reports every problem and writes nothing."""
    conn, _ = gm_connection
    item_count = Item.objects.for_club(club).count()
    shop_count = Shop.objects.for_club(club).count()
    rotation_count = Rotation.objects.for_club(club).count()

    kind = get_kind("bundle")
    try:
        kind.validate(club, {"items": [{"temp_id": "$bad", "bogus": 1}]})
        raise AssertionError("Expected ChangeInvalid")
    except ChangeInvalid as exc:
        assert exc.errors
        assert any("bogus" in t for t in exc.errors.values()), list(exc.errors.values())

    assert Item.objects.for_club(club).count() == item_count
    assert Shop.objects.for_club(club).count() == shop_count
    assert Rotation.objects.for_club(club).count() == rotation_count


def test_validate_reports_all_bundle_problems(gm_connection, club):
    """A bad item plus a bad rotation report every problem at once."""
    from agent_access.change_kinds import ChangeInvalid

    kind = get_kind("bundle")
    today = date.today().isoformat()
    yesterday = date(2020, 1, 1).isoformat()
    payload = {
        "items": [{"temp_id": "$bad", "bogus": 1}],  # bad item: unknown field
        "shops": [{"temp_id": "$shop1", "name": "Shop"}],
        "rotation": {
            "temp_id": "$r1",
            "name": "",  # bad: empty name
            "start_date": today,
            "end_date": yesterday,  # end before start -> bad
            "shops": [{"shop_id": 99999}],  # unknown shop id
        },
    }
    try:
        kind.validate(club, payload)
        raise AssertionError("Expected ChangeInvalid")
    except ChangeInvalid as exc:
        assert exc.errors
        messages = " | ".join(exc.errors.values())
        low = messages.lower()
        # Bad item, bad rotation name, unknown shop id: all at once.
        assert "bogus" in messages, messages
        assert "name" in low, messages
        assert "99999" in messages or "unknown" in low, messages

    # Nothing created (validate rolls back).
    assert Item.objects.for_club(club).count() == 0
    assert Shop.objects.for_club(club).count() == 0
    assert Rotation.objects.for_club(club).count() == 0


# =============================================================================
# A child that refs a failed shop adds no cascade error
# =============================================================================


def test_child_refs_failed_shop_no_cascade(gm_connection, club):
    """A rotation referencing a failed shop reports the shop error once, no cascade."""
    from agent_access.change_kinds import ChangeInvalid

    kind = get_kind("bundle")
    today = date.today().isoformat()
    payload = {
        "shops": [
            {
                "temp_id": "$shop1",
                "name": "",  # bad: empty name -> shop fails
            }
        ],
        "rotation": {
            "temp_id": "$r1",
            "name": "Rot",
            "start_date": today,
            "shops": [{"shop_ref": "$shop1"}],  # refs failed shop
        },
    }
    try:
        kind.validate(club, payload)
        raise AssertionError("Expected ChangeInvalid")
    except ChangeInvalid as exc:
        assert exc.errors
        # The shop error is listed; the rotation is skipped silently (no extra
        # "unknown temp id" cascade error for $shop1).
        cascade = [k for k in exc.errors.keys() if k.startswith("$r1")]
        assert not cascade, f"unexpected cascade errors: {cascade}"


# =============================================================================
# validate through services/validate.validate_proposal
# =============================================================================


def test_validate_proposal_bundle_returns_errors_list(call, gm_connection, club):
    """validate('bundle', ...) via the bundle kind returns all errors at once."""
    _, secret = gm_connection
    kind = get_kind("bundle")
    today = date.today().isoformat()
    payload = {
        "children": [
            {"temp_id": "$shop1", "kind": "shop_create", "payload": {"name": "Shop"}},
            {
                "temp_id": "$r1",
                "kind": "rotation_create",
                "payload": {"name": "Rot", "start_date": today, "shops": [{"shop_ref": "$shop1"}]},
            },
            {
                "temp_id": "$r2",
                "kind": "rotation_create",
                "payload": {"name": "Rot2", "start_date": today, "shops": [{"shop_ref": "$shop1"}]},
            },
        ],
    }
    try:
        kind.validate(club, payload)
        raise AssertionError("Expected ChangeInvalid")
    except ChangeInvalid as exc:
        assert "at most one rotation" in str(exc), str(exc)


# =============================================================================
# MCP: propose_bundle with rotation
# =============================================================================


def test_mcp_propose_bundle_with_rotation(call, gm_connection, club):
    """propose_bundle through MCP with a rotation holding shops by shop_ref."""
    _, secret = gm_connection
    today = date.today().isoformat()
    err, res = call(
        secret,
        "propose_bundle",
        name="Summer stock",
        shops=[
            {"temp_id": "$shop1", "name": "Rope Shop", "sell_percent": 100, "buy_percent": 50},
        ],
        rotation={
            "temp_id": "$rotation",
            "name": "Summer rotation",
            "start_date": today,
            "shops": [{"shop_ref": "$shop1"}],
        },
    )
    assert not err, res
    data = res["structuredContent"]
    assert data["created"] is True
    assert data["kind"] == "bundle"
    assert data["status"] == "pending"
    temp_ids = [c["temp_id"] for c in data["children"]]
    assert temp_ids == ["$shop1", "$rotation"]
    assert [c["kind"] for c in data["children"]] == ["shop_create", "rotation_create"]
    assert Shop.objects.for_club(club).count() == 0
    assert Rotation.objects.for_club(club).count() == 0


def test_mcp_propose_bundle_rotation_idempotency(call, gm_connection, club):
    """Idempotency key replay returns the existing bundle."""
    _, secret = gm_connection
    today = date.today().isoformat()
    args = dict(
        name="Summer stock",
        shops=[{"temp_id": "$shop1", "name": "Rope Shop"}],
        rotation={
            "temp_id": "$rotation",
            "name": "Summer rotation",
            "start_date": today,
            "shops": [{"shop_ref": "$shop1"}],
        },
        idempotency_key="kb-rot-1",
    )
    _, a = call(secret, "propose_bundle", **args)
    _, b = call(secret, "propose_bundle", **args)
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )


# =============================================================================
# update_pending_proposal on a bundle: add, change, drop rotation
# =============================================================================


def test_update_pending_bundle_rotation_add_change_drop(call, gm_connection, club):
    """update_pending_proposal can add, change and drop a rotation."""
    _, secret = gm_connection
    today = date.today().isoformat()
    conn, _ = gm_connection
    change, _ = _propose_bundle(
        gm_connection,
        [
            {
                "temp_id": "$shop1",
                "kind": "shop_create",
                "payload": {"name": "Rope Shop"},
            },
        ],
    )
    bundle_pk = change.pk

    # Add a rotation.
    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=bundle_pk,
        payload={
            "shops": [{"temp_id": "$shop1", "name": "Rope Shop"}],
            "rotation": {
                "temp_id": "$rotation",
                "name": "Summer rotation",
                "start_date": today,
                "shops": [{"shop_ref": "$shop1"}],
            },
        },
    )
    assert not err, res
    assert res["structuredContent"]["changed"] is True
    assert "$rotation" in res["structuredContent"]["added"]

    # Change the rotation name.
    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=bundle_pk,
        payload={
            "shops": [{"temp_id": "$shop1", "name": "Rope Shop"}],
            "rotation": {
                "temp_id": "$rotation",
                "name": "Renamed rotation",
                "start_date": today,
                "shops": [{"shop_ref": "$shop1"}],
            },
        },
    )
    assert not err, res
    assert res["structuredContent"]["changed"] is True
    assert "$rotation" in res["structuredContent"]["changed_children"]

    # Drop the rotation.
    err, res = call(
        secret,
        "update_pending_proposal",
        proposed_change_id=bundle_pk,
        payload={
            "shops": [{"temp_id": "$shop1", "name": "Rope Shop"}],
        },
    )
    assert not err, res
    assert res["structuredContent"]["changed"] is True
    assert "$rotation" in res["structuredContent"]["dropped"]


# =============================================================================
# describe_mcp mentions shop_ref for rotations
# =============================================================================


def test_describe_mcp_mentions_shop_ref_for_rotations(call, gm_connection):
    _, secret = gm_connection
    err, res = call(secret, "describe_mcp")
    assert not err
    text = res["structuredContent"]["rotation_rule"]
    assert "shop_ref" in text
    assert "bundle" in text.lower()


# =============================================================================
# Bundle detail page renders a pending rotation child
# =============================================================================


def test_bundle_detail_renders_rotation(call_view, gm_connection, club, club_admin, client):
    """Detail page renders a bundle with a pending rotation child."""
    conn, _ = gm_connection
    today = date.today().isoformat()
    children = [
        {
            "temp_id": "$shop1",
            "kind": "shop_create",
            "payload": {"name": "Rope Shop"},
        },
        {
            "temp_id": "$rotation",
            "kind": "rotation_create",
            "payload": {
                "name": "Summer rotation",
                "start_date": today,
                "shops": [{"shop_ref": "$shop1"}],
            },
        },
    ]
    change, _ = _propose_bundle(gm_connection, children)

    resp = call_view(club_admin, "bundle_detail", club.slug, change.pk, method="get")
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "$rotation" in content
    assert "Summer rotation" in content
    assert "Rope Shop" in content


def test_bundle_detail_renders_waiting_rotation(call_view, gm_connection, club, club_admin, client):
    """Detail page shows a rotation waiting for its shop."""
    conn, _ = gm_connection
    today = date.today().isoformat()
    children = [
        {
            "temp_id": "$shop1",
            "kind": "shop_create",
            "payload": {"name": "Rope Shop"},
        },
        {
            "temp_id": "$rotation",
            "kind": "rotation_create",
            "payload": {
                "name": "Summer rotation",
                "start_date": today,
                "shops": [{"shop_ref": "$shop1"}],
            },
        },
    ]
    change, _ = _propose_bundle(gm_connection, children)

    resp = call_view(club_admin, "bundle_detail", club.slug, change.pk, method="get")
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Waiting for" in content
    assert "Rope Shop" in content


# =============================================================================
# preview_rotation unit tests
# =============================================================================


def test_preview_rotation_name_not_overwritten(club):
    """preview_rotation keeps the rotation's own name, not the last shop's.

    Bug: the loop variable shadowed the rotation ``name`` field, so the card
    showed the last shop's name instead of the rotation name.
    """
    from types import SimpleNamespace

    from agent_access.previews import preview_rotation

    shop = Shop.objects.create(club=club, name="Frost Apothecary")
    today = date.today().isoformat()
    change = SimpleNamespace(
        club=club,
        kind="rotation_create",
        effective_payload={
            "name": "Winter market",
            "start_date": today,
            "end_date": today,
            "shops": [{"shop_id": shop.pk}],
        },
        before={},
        parent=None,
    )
    template, ctx = preview_rotation(change)
    assert ctx["name"] == "Winter market", ctx
    assert ctx["name"] != "Frost Apothecary", ctx


def test_preview_rotation_shop_ref_no_id_suffix(club):
    """A shop_ref prints the sibling shop name with no "(shop $...)" id."""
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from agent_access.previews import preview_rotation

    today = date.today().isoformat()
    sibling = SimpleNamespace(payload={"name": "Rope Shop"})
    parent = MagicMock()
    parent.children.filter(temp_id="$shop1").first.return_value = sibling
    change = SimpleNamespace(
        club=club,
        kind="rotation_create",
        effective_payload={
            "name": "Winter market",
            "start_date": today,
            "end_date": today,
            "shops": [{"shop_ref": "$shop1"}],
        },
        before={},
        parent=parent,
    )
    template, ctx = preview_rotation(change)
    assert ctx["name"] == "Winter market", ctx
    assert ctx["shops"] == [{"shop_id": None, "name": "Rope Shop"}], ctx


def test_preview_rotation_shop_id_shows_id_suffix(club):
    """A shop_id prints the shop name with its id suffix."""
    from types import SimpleNamespace

    from agent_access.previews import preview_rotation

    shop = Shop.objects.create(club=club, name="Existing Shop")
    today = date.today().isoformat()
    change = SimpleNamespace(
        club=club,
        kind="rotation_create",
        effective_payload={
            "name": "Winter market",
            "start_date": today,
            "end_date": today,
            "shops": [{"shop_id": shop.pk}],
        },
        before={},
        parent=None,
    )
    template, ctx = preview_rotation(change)
    assert ctx["name"] == "Winter market", ctx
    assert ctx["shops"] == [{"shop_id": shop.pk, "name": "Existing Shop"}], ctx


def test_bundle_detail_card_name_is_rotation_name(
    call_view, gm_connection, club, club_admin, client
):
    """Detail card Name shows the rotation name, not a shop name.

    Covers the rendered card: "Name" line must equal the rotation name, shop
    names must show, and "(shop $" must not appear for refs.
    """
    conn, _ = gm_connection
    today = date.today().isoformat()
    shop = Shop.objects.create(club=club, name="Frost Apothecary")
    children = [
        {
            "temp_id": "$shop1",
            "kind": "shop_create",
            "payload": {"name": "Rope Shop"},
        },
        {
            "temp_id": "$rotation",
            "kind": "rotation_create",
            "payload": {
                "name": "Winter market",
                "start_date": today,
                "shops": [{"shop_id": shop.pk}, {"shop_ref": "$shop1"}],
            },
        },
    ]
    change, _ = _propose_bundle(gm_connection, children)

    resp = call_view(club_admin, "bundle_detail", club.slug, change.pk, method="get")
    assert resp.status_code == 200
    content = resp.content.decode()
    # Name line must be the rotation name.
    assert "Winter market" in content
    # The shop name must show; no ref-id suffix.
    assert "Frost Apothecary" in content
    assert "(shop $" not in content
    # shop_id entry gets its numeric id suffix.
    assert f"(shop {shop.pk})" in content

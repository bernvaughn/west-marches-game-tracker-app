"""Tests for shop dates shorthand (story A40, part 1).

A shop proposal can carry optional start_date / end_date. They are not Shop
fields: apply must not pass them to Shop.objects.create. Approval creates the
shop and a one-shop rotation named after the shop in one transaction.
"""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable
from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.change_kinds.shop_create import rotation_summary
from agent_access.change_kinds.shop_create import validate as shop_validate
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, propose, reject, undo
from items.models import Item
from shops.models import ContentType, FavoriteShop, Rotation, Shop, ShopStock

pytestmark = pytest.mark.django_db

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

_key_counter = 0


def _next_key() -> str:
    global _key_counter
    _key_counter += 1
    return f"sc-dates-{_key_counter}"


def _propose(conn, payload=None, key=None):
    return propose(
        conn, "shop_create", payload or dict(DEFAULT_PAYLOAD), idempotency_key=key or _next_key()
    )


def _approve(club_admin, conn, payload=None):
    change, _ = _propose(conn, payload)
    change = approve(change, club_admin)
    change.refresh_from_db()
    return change, change.target


# ---------------------------------------------------------------------------
# Validate
# ---------------------------------------------------------------------------


def test_validate_both_dates(gm_connection):
    """Valid dates pass and come back as ISO strings."""
    conn, _ = gm_connection
    cleaned = shop_validate(
        conn.club,
        {"name": "Dated Shop", "start_date": "2026-06-01", "end_date": "2026-07-01"},
    )
    assert cleaned["start_date"] == "2026-06-01"
    assert cleaned["end_date"] == "2026-07-01"
    assert "rotation_id" not in cleaned


def test_validate_start_date_only(gm_connection):
    """start_date alone is valid; end_date is absent."""
    conn, _ = gm_connection
    cleaned = shop_validate(conn.club, {"name": "Dated Shop", "start_date": "2026-06-01"})
    assert cleaned["start_date"] == "2026-06-01"
    assert "end_date" not in cleaned


def test_validate_no_dates(gm_connection):
    """No dates -> no date keys in cleaned."""
    conn, _ = gm_connection
    cleaned = shop_validate(conn.club, {"name": "Dated Shop"})
    assert "start_date" not in cleaned
    assert "end_date" not in cleaned


def test_validate_end_date_without_start_refused(gm_connection):
    """end_date without start_date is refused and names end_date."""
    conn, _ = gm_connection
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(conn.club, {"name": "Dated Shop", "end_date": "2026-07-01"})
    assert "end_date" in exc.value.errors


def test_validate_end_before_start_refused(gm_connection):
    """end_date before start_date is refused."""
    conn, _ = gm_connection
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(
            conn.club, {"name": "Shop", "start_date": "2026-07-01", "end_date": "2026-06-01"}
        )
    assert "end_date" in exc.value.errors


def test_validate_bad_date_format_refused(gm_connection):
    """Bad ISO format is refused."""
    conn, _ = gm_connection
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(conn.club, {"name": "Shop", "start_date": "not-a-date"})
    assert "start_date" in exc.value.errors


def test_validate_all_problems_at_once(gm_connection, club):
    """Name clash + bad date reported together."""
    conn, _ = gm_connection
    Shop.objects.create(club=club, name="Existing Shop")
    with pytest.raises(ChangeInvalid) as exc:
        shop_validate(
            conn.club,
            {
                "name": "Existing Shop",
                "start_date": "not-a-date",
                "end_date": "2026-07-01",
            },
        )
    errors = exc.value.errors
    assert "name" in errors
    assert "start_date" in errors


# ---------------------------------------------------------------------------
# Approve / apply
# ---------------------------------------------------------------------------


def test_approve_creates_shop_and_rotation(club_admin, gm_connection):
    """Approval creates the shop plus a one-shop rotation named after it."""
    conn, _ = gm_connection
    today = timezone.localdate()
    change, shop = _approve(
        club_admin,
        conn,
        {
            **DEFAULT_PAYLOAD,
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=30)).isoformat(),
        },
    )

    assert change.status == ProposedChange.Status.APPROVED
    assert isinstance(shop, Shop)
    assert shop.club == conn.club

    rot = Rotation.objects.get(pk=change.applied["rotation_id"])
    assert rot.name == shop.name
    assert rot.open_date == today
    assert rot.close_date == today + timedelta(days=30)
    assert list(rot.shops.all()) == [shop]

    assert change.applied["rotation_id"] == rot.pk
    assert change.applied["rotation_open_date"] == today.isoformat()
    assert change.applied["rotation_close_date"] == (today + timedelta(days=30)).isoformat()


def test_approve_start_date_only_close_none(club_admin, gm_connection):
    """start_date alone -> rotation with no close date."""
    conn, _ = gm_connection
    today = timezone.localdate()
    change, shop = _approve(club_admin, conn, {**DEFAULT_PAYLOAD, "start_date": today.isoformat()})

    rot = Rotation.objects.get(pk=change.applied["rotation_id"])
    assert rot.close_date is None
    assert change.applied["rotation_open_date"] == today.isoformat()
    assert change.applied.get("rotation_close_date") is None


def test_approve_no_dates_no_rotation(club_admin, gm_connection):
    """No dates -> no rotation, shop still created."""
    conn, _ = gm_connection
    change, shop = _approve(club_admin, conn)
    assert Rotation.objects.count() == 0
    assert "rotation_id" not in change.applied


def test_reject_creates_nothing(club_admin, gm_connection):
    """Reject creates no shop and no rotation."""
    conn, _ = gm_connection
    change, _ = _propose(
        conn,
        {**DEFAULT_PAYLOAD, "start_date": "2026-06-01", "end_date": "2026-07-01"},
    )
    reject(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REJECTED
    assert Shop.objects.for_club(conn.club).count() == 0
    assert Rotation.objects.for_club(conn.club).count() == 0


def test_pending_creates_nothing(gm_connection):
    """A pending proposal writes nothing."""
    conn, _ = gm_connection
    _propose(
        conn,
        {**DEFAULT_PAYLOAD, "start_date": "2026-06-01", "end_date": "2026-07-01"},
    )
    assert Shop.objects.for_club(conn.club).count() == 0
    assert Rotation.objects.for_club(conn.club).count() == 0


# ---------------------------------------------------------------------------
# Street and agenda
# ---------------------------------------------------------------------------


def test_shop_shows_on_street_and_agenda_after_approval(club_admin, gm_connection, club, client):
    """An approved dated shop shows on the street and agenda while in range."""
    conn, _ = gm_connection
    today = timezone.localdate()
    change, shop = _approve(
        club_admin,
        conn,
        {
            **DEFAULT_PAYLOAD,
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=30)).isoformat(),
        },
    )

    from shops.services import open_shops

    assert shop in open_shops(club, today)

    client.force_login(club_admin)
    url = reverse("downtime:agenda", args=[club.slug])
    resp = client.get(url)
    assert resp.status_code == 200
    html = resp.content.decode()
    assert shop.name in html


def test_shop_out_of_range_does_not_show(club_admin, gm_connection, club):
    """A shop whose rotation is not open today does not show on the street."""
    conn, _ = gm_connection
    today = timezone.localdate()
    future = today + timedelta(days=30)
    _approve(
        club_admin,
        conn,
        {
            **DEFAULT_PAYLOAD,
            "start_date": future.isoformat(),
            "end_date": (future + timedelta(days=30)).isoformat(),
        },
    )

    from shops.services import open_shops

    assert Shop.objects.for_club(club).count() == 1
    assert Shop.objects.for_club(club).first() not in open_shops(club, today)


# ---------------------------------------------------------------------------
# Undo
# ---------------------------------------------------------------------------


def test_undo_removes_shop_and_rotation(club_admin, gm_connection):
    """Undo deletes the rotation, then the shop."""
    conn, _ = gm_connection
    today = timezone.localdate()
    change, shop = _approve(
        club_admin,
        conn,
        {
            **DEFAULT_PAYLOAD,
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=30)).isoformat(),
        },
    )
    shop_pk = shop.pk
    rot_pk = change.applied["rotation_id"]

    undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert not Shop.objects.filter(pk=shop_pk).exists()
    assert not Rotation.objects.filter(pk=rot_pk).exists()


def test_undo_refuses_when_rotation_gained_second_shop(club_admin, gm_connection, club):
    """Undo refuses when the rotation holds another shop."""
    conn, _ = gm_connection
    today = timezone.localdate()
    change, shop = _approve(
        club_admin,
        conn,
        {
            **DEFAULT_PAYLOAD,
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=30)).isoformat(),
        },
    )
    rot_pk = change.applied["rotation_id"]
    other_shop = Shop.objects.create(club=club, name="Other Shop")
    rotation = Rotation.objects.get(pk=rot_pk)
    rotation.shops.add(other_shop)

    with pytest.raises(ChangeNotUndoable, match="The shop is in a rotation"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert Shop.objects.filter(pk=shop.pk).exists()
    assert Rotation.objects.filter(pk=rot_pk).exists()


def test_undo_refuses_when_rotation_edited(club_admin, gm_connection):
    """Undo refuses when the rotation's name or dates were changed."""
    conn, _ = gm_connection
    today = timezone.localdate()
    change, shop = _approve(
        club_admin,
        conn,
        {
            **DEFAULT_PAYLOAD,
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=30)).isoformat(),
        },
    )
    rot_pk = change.applied["rotation_id"]
    rotation = Rotation.objects.get(pk=rot_pk)
    rotation.name = "Renamed Rotation"
    rotation.save()

    with pytest.raises(ChangeNotUndoable, match="The shop is in a rotation"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


def test_undo_when_rotation_already_gone(club_admin, gm_connection):
    """If an admin deleted the rotation, undo still removes the shop."""
    conn, _ = gm_connection
    today = timezone.localdate()
    change, shop = _approve(
        club_admin,
        conn,
        {
            **DEFAULT_PAYLOAD,
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=30)).isoformat(),
        },
    )
    rot_pk = change.applied["rotation_id"]
    Rotation.objects.filter(pk=rot_pk).delete()

    undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert not Shop.objects.filter(pk=shop.pk).exists()


def test_undo_refusals_still_hold_and_leave_rotation(club_admin, gm_connection, character):
    """Edited/stock/favourite/ledger refusals still hold and leave the rotation."""
    conn, _ = gm_connection
    today = timezone.localdate()
    from ledger.models import LedgerEntry

    def _shop_payload(name):
        return {**DEFAULT_PAYLOAD, "name": name, "start_date": today.isoformat()}

    # edited
    change, shop = _approve(club_admin, conn, _shop_payload("Edited Shop"))
    rot_pk = change.applied["rotation_id"]
    shop.description = "Edited"
    shop.save()
    with pytest.raises(ChangeNotUndoable, match="The shop was edited after it was created"):
        undo(change, club_admin)
    assert Rotation.objects.filter(pk=rot_pk).exists()
    assert Shop.objects.filter(pk=shop.pk).exists()

    # stock
    change, shop = _approve(club_admin, conn, _shop_payload("Stock Shop"))
    rot_pk = change.applied["rotation_id"]
    item = Item.objects.create(club=conn.club, name="Test Item", value_cp=10)
    ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=5)
    with pytest.raises(ChangeNotUndoable, match="The shop has stock"):
        undo(change, club_admin)
    assert Rotation.objects.filter(pk=rot_pk).exists()

    # favourite
    change, shop = _approve(club_admin, conn, _shop_payload("Fav Shop"))
    rot_pk = change.applied["rotation_id"]
    shop_ct = ContentType.objects.get_for_model(Shop)
    FavoriteShop.objects.create(character=character, content_type=shop_ct, object_id=shop.pk)
    with pytest.raises(ChangeNotUndoable, match="The shop is a favourite"):
        undo(change, club_admin)
    assert Rotation.objects.filter(pk=rot_pk).exists()

    # ledger
    change, shop = _approve(club_admin, conn, _shop_payload("Ledger Shop"))
    rot_pk = change.applied["rotation_id"]
    LedgerEntry.objects.create(club=conn.club, character=character, kind="award", shop=shop)
    with pytest.raises(ChangeNotUndoable, match="The shop has ledger history"):
        undo(change, club_admin)
    assert Rotation.objects.filter(pk=rot_pk).exists()


# ---------------------------------------------------------------------------
# Diff and preview
# ---------------------------------------------------------------------------


def test_diff_shows_rotation_rows(club_admin, gm_connection):
    """Diff appends Rotation name / Opens / Closes rows."""
    conn, _ = gm_connection
    today = timezone.localdate()
    change, _ = _propose(
        conn,
        {
            **DEFAULT_PAYLOAD,
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=30)).isoformat(),
        },
    )
    change.refresh_from_db()
    kind = get_kind("shop_create")
    rows = kind.diff(change)
    labels = {row.label: row.after for row in rows}
    assert labels["Rotation name"] == DEFAULT_PAYLOAD["name"]
    assert labels["Opens"] == today.isoformat()
    assert labels["Closes"] == (today + timedelta(days=30)).isoformat()


def test_diff_no_close_date(club_admin, gm_connection):
    """start_date only -> Closes shows 'no close date'."""
    conn, _ = gm_connection
    today = timezone.localdate()
    change, _ = _propose(conn, {**DEFAULT_PAYLOAD, "start_date": today.isoformat()})
    change.refresh_from_db()
    kind = get_kind("shop_create")
    rows = kind.diff(change)
    labels = {row.label: row.after for row in rows}
    assert labels["Closes"] == "no close date"


def test_diff_no_dates_rotation_none(club_admin, gm_connection):
    """No dates -> one 'Rotation' row with the no-rotation note."""
    conn, _ = gm_connection
    change, _ = _propose(conn)
    change.refresh_from_db()
    kind = get_kind("shop_create")
    rows = kind.diff(change)
    labels = {row.label: row.after for row in rows}
    assert labels["Rotation"] == "None. The shop will not show until a rotation holds it."


def test_rotation_summary_helper():
    """rotation_summary formats the date fragment."""
    assert rotation_summary({"start_date": "2026-06-01", "end_date": "2026-07-01"}) == (
        ", opens 2026-06-01, 2026-07-01"
    )
    assert rotation_summary({"start_date": "2026-06-01"}) == ", opens 2026-06-01, no close date"
    assert rotation_summary({}) == ""


# ---------------------------------------------------------------------------
# Bundle
# ---------------------------------------------------------------------------


def test_bundle_shop_with_dates_approve_whole(club_admin, gm_connection):
    """Bundle: shop with dates, approve whole bundle."""
    conn, _ = gm_connection
    today = timezone.localdate()
    children = [
        {
            "temp_id": "$shop1",
            "kind": "shop_create",
            "payload": {
                "name": "Bundle Shop",
                "start_date": today.isoformat(),
                "end_date": (today + timedelta(days=30)).isoformat(),
            },
        }
    ]
    change, _ = propose_bundle_svc(conn, children, name="Dated bundle")
    change = approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    applied = change.applied["children"]
    shop_id = applied["$shop1"]["id"]
    shop = Shop.objects.get(pk=shop_id)
    rot = Rotation.objects.get(shops=shop)
    assert rot.name == shop.name
    assert rot.open_date == today


def test_bundle_approve_one_child_alone(club_admin, gm_connection):
    """Bundle: approve one shop child alone creates the shop and rotation."""
    from agent_access.change_kinds.bundle import approve_child as bundle_approve_child

    conn, _ = gm_connection
    today = timezone.localdate()
    children = [
        {
            "temp_id": "$shop1",
            "kind": "shop_create",
            "payload": {
                "name": "Bundle Shop",
                "start_date": today.isoformat(),
                "end_date": (today + timedelta(days=30)).isoformat(),
            },
        }
    ]
    change, _ = propose_bundle_svc(conn, children, name="Dated bundle")
    shop_child = change.children.get(temp_id="$shop1")
    bundle_approve_child(shop_child, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert Shop.objects.for_club(conn.club).count() == 1
    assert Rotation.objects.for_club(conn.club).count() == 1


def test_bundle_dry_run_rolls_back(gm_connection, club):
    """validate('bundle', ...) shows dates and leaves no Rotation rows."""
    kind = get_kind("bundle")
    today = timezone.localdate()
    cleaned = kind.validate(
        club,
        {
            "name": "Dated bundle",
            "shops": [
                {
                    "temp_id": "$shop1",
                    "name": "Bundle Shop",
                    "start_date": today.isoformat(),
                    "end_date": (today + timedelta(days=30)).isoformat(),
                }
            ],
        },
    )
    shop_child = cleaned["children"][0]
    assert shop_child["payload"]["start_date"] == today.isoformat()
    assert shop_child["payload"]["end_date"] == (today + timedelta(days=30)).isoformat()
    assert Rotation.objects.for_club(club).count() == 0
    assert Shop.objects.for_club(club).count() == 0


def test_bundle_undo_removes_rotation(club_admin, gm_connection):
    """Bundle undo removes the shop and its rotation."""
    conn, _ = gm_connection
    today = timezone.localdate()
    children = [
        {
            "temp_id": "$shop1",
            "kind": "shop_create",
            "payload": {
                "name": "Bundle Shop",
                "start_date": today.isoformat(),
                "end_date": (today + timedelta(days=30)).isoformat(),
            },
        }
    ]
    change, _ = propose_bundle_svc(conn, children, name="Dated bundle")
    change = approve(change, club_admin)
    rot_pk = change.applied["children"]["$shop1"].get("rotation_id")
    shop_id = change.applied["children"]["$shop1"]["id"]

    undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert not Shop.objects.filter(pk=shop_id).exists()
    assert not Rotation.objects.filter(pk=rot_pk).exists()


# ---------------------------------------------------------------------------
# MCP propose_shop tool
# ---------------------------------------------------------------------------


def _mcp_call(secret, tool, **arguments):
    import json

    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }
    headers = {
        "HTTP_ACCEPT": "application/json, text/event-stream",
        "HTTP_MCP_PROTOCOL_VERSION": "2025-11-25",
        "HTTP_AUTHORIZATION": f"Bearer {secret}",
    }
    response = Client().post(
        "/mcp", data=json.dumps(body), content_type="application/json", **headers
    )
    data = response.json()
    result = data.get("result", data)
    is_error = result.get("isError", False)
    return is_error, result


def test_mcp_propose_shop_with_dates(gm_connection):
    """propose_shop MCP tool accepts start_date/end_date."""
    conn, secret = gm_connection
    today = timezone.localdate()
    err, res = _mcp_call(
        secret,
        "propose_shop",
        name="MCP Dated Shop",
        start_date=today.isoformat(),
        end_date=(today + timedelta(days=30)).isoformat(),
    )
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert data["payload"]["start_date"] == today.isoformat()
    assert data["payload"]["end_date"] == (today + timedelta(days=30)).isoformat()


def test_mcp_propose_shop_end_without_start(gm_connection):
    """propose_shop end_date without start_date -> ToolError naming end_date."""
    conn, secret = gm_connection
    err, res = _mcp_call(secret, "propose_shop", name="MCP Shop", end_date="2026-07-01")
    assert err
    text = res["content"][0]["text"]
    assert "end_date" in text


def test_mcp_propose_shop_idempotency(gm_connection):
    """Same idempotency key returns the existing proposal."""
    conn, secret = gm_connection
    today = timezone.localdate()
    err1, res1 = _mcp_call(
        secret,
        "propose_shop",
        name="Idempotent Shop",
        start_date=today.isoformat(),
        idempotency_key="key-1",
    )
    assert not err1
    err2, res2 = _mcp_call(
        secret,
        "propose_shop",
        name="Idempotent Shop",
        start_date=today.isoformat(),
        idempotency_key="key-1",
    )
    assert not err2
    assert res2["structuredContent"]["created"] is False


def test_describe_mcp_shop_dates_rule(gm_connection):
    """describe_mcp includes shop_dates_rule."""
    conn, secret = gm_connection
    import json

    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "describe_mcp", "arguments": {}},
    }
    headers = {
        "HTTP_ACCEPT": "application/json, text/event-stream",
        "HTTP_MCP_PROTOCOL_VERSION": "2025-11-25",
        "HTTP_AUTHORIZATION": f"Bearer {secret}",
    }
    response = Client().post(
        "/mcp", data=json.dumps(body), content_type="application/json", **headers
    )
    data = response.json()
    result = data.get("result", data)
    assert "shop_dates_rule" in result["structuredContent"]
    assert "start_date" in result["structuredContent"]["shop_dates_rule"]
    assert "end_date" in result["structuredContent"]["shop_dates_rule"]

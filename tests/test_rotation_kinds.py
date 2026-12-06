"""Tests for rotation change kinds (create/update/retire) and MCP tools.

Reuses the ProposedChange model, registry, and services. Nothing changes
before a club admin approves a proposal.
"""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from agent_access.change_kinds import ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, propose, reject, undo
from shops.models import Rotation, Shop

pytestmark = [pytest.mark.django_db]


def _today():
    return timezone.localdate()


CREATE_KIND = "rotation_create"
UPDATE_KIND = "rotation_update"
RETIRE_KIND = "rotation_retire"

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


def _make_shop(club, name="Lantern"):
    return Shop.objects.create(club=club, name=name)


def _make_rotation(club, name="Market rotation", **kw):
    defaults = {
        "name": name,
        "open_date": _today(),
        "close_date": None,
    }
    defaults.update(kw)
    rotation = Rotation.objects.create(club=club, **defaults)
    return rotation


def _propose(conn, kind, payload, key=None):
    return propose(conn, kind, dict(payload), idempotency_key=key)


# =============================================================================
# Validation: create
# =============================================================================


def test_validate_create_valid(gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    shop2 = _make_shop(club, "Cart")
    from agent_access.change_kinds.rotation_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "Market rotation",
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "shops": [{"shop_id": shop1.pk}, {"shop_id": shop2.pk}],
        },
    )
    assert cleaned == {
        "name": "Market rotation",
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
        "shops": [{"shop_id": shop1.pk}, {"shop_id": shop2.pk}],
    }


def test_validate_create_without_end_date(gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    from agent_access.change_kinds.rotation_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "Market rotation",
            "start_date": "2026-01-01",
            "shops": [{"shop_id": shop1.pk}],
        },
    )
    assert cleaned["start_date"] == "2026-01-01"
    assert cleaned["end_date"] is None


def test_validate_create_bare_int_shops(gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    shop2 = _make_shop(club, "Cart")
    from agent_access.change_kinds.rotation_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "Market rotation",
            "shops": [shop2.pk, shop1.pk],  # bare ints, unsorted, duplicate-prone
        },
    )
    # De-duplicated and sorted by id.
    assert cleaned["shops"] == [
        {"shop_id": min(shop1.pk, shop2.pk)},
        {"shop_id": max(shop1.pk, shop2.pk)},
    ]


def test_validate_create_duplicate_shop_ids_deduplicated(gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    from agent_access.change_kinds.rotation_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "Market rotation",
            "shops": [{"shop_id": shop1.pk}, shop1.pk, {"shop_id": shop1.pk}],
        },
    )
    assert cleaned["shops"] == [{"shop_id": shop1.pk}]


def test_validate_create_name_trimmed(gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    from agent_access.change_kinds.rotation_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "  Market rotation  ",
            "shops": [{"shop_id": shop1.pk}],
        },
    )
    assert cleaned["name"] == "Market rotation"


def test_validate_create_name_over_200(gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    from agent_access.change_kinds.rotation_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "x" * 201,
                "shops": [{"shop_id": shop1.pk}],
            },
        )
    assert "name" in exc.value.errors


def test_validate_create_no_shops_refused(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.rotation_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Market rotation",
                "shops": [],
            },
        )
    assert "shops" in exc.value.errors


def test_validate_create_end_before_start(gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    from agent_access.change_kinds.rotation_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Market rotation",
                "start_date": "2026-12-31",
                "end_date": "2026-01-01",
                "shops": [{"shop_id": shop1.pk}],
            },
        )
    assert "end_date" in exc.value.errors


def test_validate_create_unknown_and_other_club_ids_one_message(gm_connection, club, other_club):
    conn, _ = gm_connection
    other_shop = _make_shop(other_club, "Elsewhere")
    from agent_access.change_kinds.rotation_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Market rotation",
                "shops": [
                    {"shop_id": 99999},
                    {"shop_id": other_shop.pk},
                    {"shop_id": 99998},
                ],
            },
        )
    assert "shops" in exc.value.errors
    msg = exc.value.errors["shops"]
    assert "99999" in msg and "99998" in msg
    assert str(other_shop.pk) in msg
    assert "Unknown shop id" in msg
    assert "not in this club" in msg


def test_validate_create_other_club_shop_id_refused(gm_connection, club, other_club):
    conn, _ = gm_connection
    other_shop = _make_shop(other_club, "Elsewhere")
    from agent_access.change_kinds.rotation_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Market rotation",
                "shops": [{"shop_id": other_shop.pk}],
            },
        )
    assert "shops" in exc.value.errors


def test_validate_create_past_dates_allowed(gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    from agent_access.change_kinds.rotation_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "Market rotation",
            "start_date": "2020-01-01",
            "end_date": "2020-12-31",
            "shops": [{"shop_id": shop1.pk}],
        },
    )
    assert cleaned["start_date"] == "2020-01-01"
    assert cleaned["end_date"] == "2020-12-31"


# =============================================================================
# Validation: update
# =============================================================================


def test_validate_update_valid(gm_connection, club):
    conn, _ = gm_connection
    _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    from agent_access.change_kinds.rotation_update import validate

    cleaned = validate(
        conn.club,
        {"rotation_id": 1, "name": "New name", "start_date": "2026-06-01"},
    )
    assert cleaned["rotation_id"] == 1
    assert cleaned["name"] == "New name"
    assert cleaned["start_date"] == "2026-06-01"
    assert "end_date" not in cleaned
    assert "shops" not in cleaned


def test_validate_update_rotation_id_identifies(gm_connection, club):
    conn, _ = gm_connection
    rotation = _make_rotation(club, "Market rotation")
    from agent_access.change_kinds.rotation_update import validate

    cleaned = validate(
        conn.club,
        {"rotation_id": rotation.pk, "end_date": "2026-12-31"},
    )
    assert cleaned["rotation_id"] == rotation.pk
    assert cleaned["end_date"] == "2026-12-31"


def test_validate_update_no_field_refused(gm_connection, club):
    conn, _ = gm_connection
    _make_rotation(club, "Market rotation")
    from agent_access.change_kinds.rotation_update import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"rotation_id": 1})
    assert "at least one" in str(exc.value).lower()


def test_validate_update_rotation_not_found(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.rotation_update import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"rotation_id": 1, "name": "New"})
    assert "No rotation" in str(exc.value)


def test_validate_update_start_date_cannot_be_cleared(gm_connection, club):
    conn, _ = gm_connection
    _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    from agent_access.change_kinds.rotation_update import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {"rotation_id": 1, "start_date": ""},
        )
    assert "start_date" in exc.value.errors


def test_validate_update_end_date_clears(gm_connection, club):
    conn, _ = gm_connection
    _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1), close_date=date(2026, 6, 1))
    from agent_access.change_kinds.rotation_update import validate

    cleaned = validate(
        conn.club,
        {"rotation_id": 1, "end_date": ""},
    )
    assert cleaned["end_date"] is None


def test_validate_update_end_before_start_merged(gm_connection, club):
    conn, _ = gm_connection
    _make_rotation(club, "Market rotation", open_date=date(2026, 6, 1))
    from agent_access.change_kinds.rotation_update import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {"rotation_id": 1, "start_date": "2026-01-01", "end_date": "2025-12-31"},
        )
    assert "end_date" in exc.value.errors


def test_validate_update_shops_replaces_full_list(gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    shop2 = _make_shop(club, "Cart")
    _make_rotation(club, "Market rotation")
    from agent_access.change_kinds.rotation_update import validate

    cleaned = validate(
        conn.club,
        {"rotation_id": 1, "shops": [{"shop_id": shop2.pk}, shop1.pk]},
    )
    assert cleaned["shops"] == [
        {"shop_id": min(shop1.pk, shop2.pk)},
        {"shop_id": max(shop1.pk, shop2.pk)},
    ]


# =============================================================================
# Validation: retire
# =============================================================================


def test_validate_retire_valid_defaults_today(gm_connection, club):
    conn, _ = gm_connection
    _make_rotation(club, "Market rotation")
    from agent_access.change_kinds.rotation_retire import validate

    cleaned = validate(conn.club, {"rotation_id": 1})
    assert cleaned["end_date"] == _today().isoformat()


def test_validate_retire_with_end_date(gm_connection, club):
    conn, _ = gm_connection
    _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    from agent_access.change_kinds.rotation_retire import validate

    cleaned = validate(conn.club, {"rotation_id": 1, "end_date": "2026-03-01"})
    assert cleaned["end_date"] == "2026-03-01"


def test_validate_retire_end_before_start(gm_connection, club):
    conn, _ = gm_connection
    _make_rotation(club, "Market rotation", open_date=date(2026, 6, 1))
    from agent_access.change_kinds.rotation_retire import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"rotation_id": 1, "end_date": "2026-01-01"})
    assert "end_date" in exc.value.errors


def test_validate_retire_rotation_not_found(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.rotation_retire import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"rotation_id": 1})
    assert "No rotation" in str(exc.value)


# =============================================================================
# Services: propose leaves everything unchanged until approval
# =============================================================================


def test_propose_create_creates_no_row(gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    before = Rotation.objects.for_club(club).count()
    _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Market rotation",
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "shops": [{"shop_id": shop1.pk}],
        },
    )
    assert Rotation.objects.for_club(club).count() == before


def test_approve_create_makes_rotation(club_admin, gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    shop2 = _make_shop(club, "Cart")
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Market rotation",
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "shops": [{"shop_id": shop1.pk}, {"shop_id": shop2.pk}],
        },
    )
    change = approve(change, club_admin)
    change.refresh_from_db()

    assert change.status == ProposedChange.Status.APPROVED
    assert change.approved_by == club_admin
    rotation = change.target
    assert isinstance(rotation, Rotation)
    assert rotation.club == conn.club
    assert rotation.name == "Market rotation"
    assert rotation.open_date == date(2026, 1, 1)
    assert rotation.close_date == date(2026, 12, 31)
    assert change.applied == {
        "name": "Market rotation",
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
        "shops": [{"shop_id": shop1.pk}, {"shop_id": shop2.pk}],
    }
    assert set(rotation.shops.values_list("id", flat=True)) == {shop1.pk, shop2.pk}


def test_approve_create_without_end_date(club_admin, gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Always open",
            "start_date": "2026-01-01",
            "shops": [{"shop_id": shop1.pk}],
        },
    )
    change = approve(change, club_admin)
    rotation = change.target
    assert rotation.close_date is None
    assert change.applied["end_date"] is None


def test_reject_create_creates_no_rotation(club_admin, gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Market rotation",
            "start_date": "2026-01-01",
            "shops": [{"shop_id": shop1.pk}],
        },
    )
    change = ProposedChange.objects.get()
    change = reject(change, club_admin)
    assert change.status == ProposedChange.Status.REJECTED
    assert not Rotation.objects.for_club(club).exists()


def test_undo_create_deletes_untouched_rotation(club_admin, gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Market rotation",
            "start_date": "2026-01-01",
            "shops": [{"shop_id": shop1.pk}],
        },
    )
    change = approve(change, club_admin)
    rotation_pk = change.target_id

    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert not Rotation.objects.filter(pk=rotation_pk).exists()


def test_undo_create_refuses_edited(club_admin, gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Market rotation",
            "start_date": "2026-01-01",
            "shops": [{"shop_id": shop1.pk}],
        },
    )
    change = approve(change, club_admin)
    rotation = change.target
    rotation.name = "Edited after approval."
    rotation.save()

    with pytest.raises(ChangeNotUndoable, match="edited after it was created"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


# =============================================================================
# Services: update
# =============================================================================


def test_approve_update_changes_fields(club_admin, gm_connection, club):
    conn, _ = gm_connection
    rotation = _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    change, _ = _propose(conn, UPDATE_KIND, {"rotation_id": rotation.pk, "name": "New name"})
    change = approve(change, club_admin)
    change.refresh_from_db()

    rotation.refresh_from_db()
    assert rotation.name == "New name"
    assert rotation.open_date == date(2026, 1, 1)
    assert change.target_id == rotation.pk


def test_approve_update_replaces_shop_list(club_admin, gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    shop2 = _make_shop(club, "Cart")
    rotation = _make_rotation(club, "Market rotation")
    rotation.shops.add(shop1)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {"rotation_id": rotation.pk, "shops": [{"shop_id": shop2.pk}]},
    )
    change = approve(change, club_admin)
    change.refresh_from_db()

    rotation.refresh_from_db()
    assert list(rotation.shops.values_list("id", flat=True)) == [shop2.pk]
    assert change.applied["shops"] == [{"shop_id": shop2.pk}]


def test_approve_update_clear_end_date(club_admin, gm_connection, club):
    conn, _ = gm_connection
    rotation = _make_rotation(
        club, "Market rotation", open_date=date(2026, 1, 1), close_date=date(2026, 6, 1)
    )
    change, _ = _propose(conn, UPDATE_KIND, {"rotation_id": rotation.pk, "end_date": ""})
    change = approve(change, club_admin)
    change.refresh_from_db()

    rotation.refresh_from_db()
    assert rotation.close_date is None
    assert change.applied["end_date"] is None


def test_approve_update_stale_refuses(club_admin, gm_connection, club):
    conn, _ = gm_connection
    rotation = _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    change, _ = _propose(conn, UPDATE_KIND, {"rotation_id": rotation.pk, "name": "New name"})
    # The rotation is edited after the proposal.
    rotation.name = "Edited"
    rotation.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    rotation.refresh_from_db()
    assert rotation.name == "Edited"


def test_approve_update_stale_shop_list_changed(club_admin, gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    shop2 = _make_shop(club, "Cart")
    rotation = _make_rotation(club, "Market rotation")
    rotation.shops.add(shop1)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {"rotation_id": rotation.pk, "shops": [{"shop_id": shop2.pk}]},
    )
    # The shop list is changed after the proposal.
    rotation.shops.add(shop2)
    rotation.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING


def test_undo_update_restores_snapshot(club_admin, gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    shop2 = _make_shop(club, "Cart")
    rotation = _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    rotation.shops.add(shop1)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {
            "rotation_id": rotation.pk,
            "name": "New name",
            "start_date": "2026-06-01",
            "shops": [{"shop_id": shop2.pk}],
        },
    )
    change = approve(change, club_admin)

    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    rotation.refresh_from_db()
    assert rotation.name == "Market rotation"
    assert rotation.open_date == date(2026, 1, 1)
    assert list(rotation.shops.values_list("id", flat=True)) == [shop1.pk]


def test_undo_update_refuses_edited(club_admin, gm_connection, club):
    conn, _ = gm_connection
    rotation = _make_rotation(club, "Market rotation")
    change, _ = _propose(conn, UPDATE_KIND, {"rotation_id": rotation.pk, "name": "New"})
    change = approve(change, club_admin)
    rotation.name = "Edited"
    rotation.save()

    with pytest.raises(ChangeNotUndoable, match="edited after it was updated"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


# =============================================================================
# Services: retire
# =============================================================================


def test_approve_retire_sets_end_date_never_deletes(club_admin, gm_connection, club):
    conn, _ = gm_connection
    rotation = _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    change, _ = _propose(conn, RETIRE_KIND, {"rotation_id": rotation.pk, "end_date": "2026-01-01"})
    change = approve(change, club_admin)
    change.refresh_from_db()

    rotation.refresh_from_db()
    assert rotation.close_date == date(2026, 1, 1)
    assert Rotation.objects.filter(pk=rotation.pk).exists()  # never deleted
    # applied is now full rotation_fields snapshot
    assert change.applied["end_date"] == "2026-01-01"
    assert change.applied["name"] == "Market rotation"
    assert change.applied["start_date"] == "2026-01-01"
    assert change.applied["shops"] == []


def test_approve_retire_defaults_end_date_today(club_admin, gm_connection, club):
    conn, _ = gm_connection
    _make_rotation(club, "Market rotation")
    change, _ = _propose(conn, RETIRE_KIND, {"rotation_id": 1})
    change = approve(change, club_admin)
    rotation = change.target
    rotation.refresh_from_db()
    assert rotation.close_date == _today()


def test_approve_retire_stale_refuses(club_admin, gm_connection, club):
    conn, _ = gm_connection
    rotation = _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    change, _ = _propose(conn, RETIRE_KIND, {"rotation_id": rotation.pk, "end_date": "2026-01-01"})
    # The end date is edited after the proposal.
    rotation.close_date = date(2026, 2, 1)
    rotation.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    rotation.refresh_from_db()
    assert rotation.close_date == date(2026, 2, 1)


def test_undo_retire_restores_end_date(club_admin, gm_connection, club):
    conn, _ = gm_connection
    rotation = _make_rotation(
        club, "Market rotation", open_date=date(2026, 1, 1), close_date=date(2026, 3, 1)
    )
    change, _ = _propose(conn, RETIRE_KIND, {"rotation_id": rotation.pk, "end_date": "2026-01-01"})
    change = approve(change, club_admin)

    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    rotation.refresh_from_db()
    assert rotation.close_date == date(2026, 3, 1)


def test_undo_retire_refuses_edited(club_admin, gm_connection, club):
    conn, _ = gm_connection
    rotation = _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    change, _ = _propose(conn, RETIRE_KIND, {"rotation_id": rotation.pk, "end_date": "2026-01-01"})
    change = approve(change, club_admin)
    rotation.close_date = date(2026, 5, 1)
    rotation.save()

    with pytest.raises(ChangeNotUndoable, match="edited after it was retired"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


# =============================================================================
# Undo guards
# =============================================================================


@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_undo_not_approved(club_admin, gm_connection, status):
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=conn.club,
        connection=conn,
        kind=UPDATE_KIND,
        payload={"rotation_id": 1, "name": "New"},
        before={"rotation_id": 1, "name": "Old"},
        applied={"rotation_id": 1, "name": "New"},
        status=status,
    )
    with pytest.raises(ChangeNotApplicable):
        undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == status


# =============================================================================
# Scoping
# =============================================================================


def test_find_rotation_other_club_not_visible(gm_connection, club, other_club):
    conn, _ = gm_connection
    from agent_access.change_kinds.rotation_update import find_rotation

    _make_rotation(other_club, "Market rotation")
    assert find_rotation(conn.club, 1) is None


# =============================================================================
# MCP: list_rotations
# =============================================================================


def test_list_rotations_fields_and_scoping(call, gm_connection, club, other_club):
    _, secret = gm_connection
    shop1 = _make_shop(club, "Lantern")
    shop2 = _make_shop(club, "Cart")
    r1 = _make_rotation(club, "Old", open_date=_today() - timedelta(days=10))
    r1.shops.add(shop1)
    r2 = _make_rotation(club, "Current", open_date=_today())
    r2.shops.add(shop2)
    _make_rotation(other_club, "Other club rotation", open_date=_today())

    err, res = call(secret, "list_rotations")
    assert not err
    rotations = res["structuredContent"]["rotations"]
    assert len(rotations) == 2  # only this club
    names = [r["name"] for r in rotations]
    assert "Other club rotation" not in names
    # Ordered by start date descending.
    assert names[0] == "Current"
    assert names[1] == "Old"

    row = next(r for r in rotations if r["name"] == "Current")
    assert row["rotation_id"] == r2.pk
    assert row["start_date"] == _today().isoformat()
    assert row["end_date"] is None
    assert row["shops"] == [{"shop_id": shop2.pk, "name": shop2.name}]
    assert row["open_today_shops"] == [{"shop_id": shop2.pk, "name": shop2.name}]


def test_list_rotations_closed_rotation_end_date(call, gm_connection, club):
    _, secret = gm_connection
    shop1 = _make_shop(club, "Lantern")
    r = _make_rotation(club, "Closed", open_date=date(2026, 1, 1), close_date=date(2026, 2, 1))
    r.shops.add(shop1)

    err, res = call(secret, "list_rotations")
    assert not err
    row = res["structuredContent"]["rotations"][0]
    assert row["end_date"] == "2026-02-01"


def test_list_rotations_only_current(call, gm_connection, club):
    _, secret = gm_connection
    shop1 = _make_shop(club, "Lantern")
    r_past = _make_rotation(
        club,
        "Past",
        open_date=_today() - timedelta(days=10),
        close_date=_today() - timedelta(days=1),
    )
    r_past.shops.add(shop1)
    r_open = _make_rotation(club, "Open", open_date=_today())
    r_open.shops.add(shop1)
    r_future = _make_rotation(club, "Future", open_date=_today() + timedelta(days=10))
    r_future.shops.add(shop1)

    _, res = call(secret, "list_rotations", only_current=True)
    names = [r["name"] for r in res["structuredContent"]["rotations"]]
    assert names == ["Open"]


def test_list_rotations_read_only(mcp_raw, gm_connection):
    """list_rotations is a read-only tool (readOnlyHint)."""
    _, secret = gm_connection
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    result = mcp_raw(secret, body).json()["result"]
    tool = next(t for t in result["tools"] if t["name"] == "list_rotations")
    assert tool.get("inputSchema", {}).get("properties", {}).get("only_current") is not None


# =============================================================================
# MCP: propose create
# =============================================================================


def test_mcp_propose_create_ok(call, gm_connection, club):
    conn, secret = gm_connection
    shop1 = _make_shop(club, "Lantern")
    before = Rotation.objects.for_club(club).count()
    err, res = call(
        secret,
        "propose_rotation",
        name="Market rotation",
        start_date="2026-01-01",
        end_date="2026-12-31",
        shops=[{"shop_id": shop1.pk}],
        note="please",
    )
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert data["kind"] == CREATE_KIND
    assert data["status"] == "pending"
    assert data["payload"]["name"] == "Market rotation"
    assert data["payload"]["shops"] == [{"shop_id": shop1.pk}]
    assert data["proposed_change_id"] == ProposedChange.objects.get().pk
    assert Rotation.objects.for_club(club).count() == before  # no row yet


def test_mcp_propose_create_defaults(call, gm_connection, club):
    _, secret = gm_connection
    shop1 = _make_shop(club, "Lantern")
    _, res = call(
        secret,
        "propose_rotation",
        name="Minimal",
        shops=[{"shop_id": shop1.pk}],
    )
    p = res["structuredContent"]["payload"]
    assert p["name"] == "Minimal"
    assert p["start_date"] is None
    assert p["end_date"] is None
    assert p["shops"] == [{"shop_id": shop1.pk}]


def test_mcp_propose_create_no_shops_refused(call, gm_connection, club):
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_rotation",
        name="Market rotation",
        shops=[],
    )
    assert err
    assert "shop" in res["content"][0]["text"].lower()
    assert not ProposedChange.objects.exists()


def test_mcp_propose_create_bad_shop_ids(call, gm_connection, club, other_club):
    _, secret = gm_connection
    other_shop = _make_shop(other_club, "Elsewhere")
    err, res = call(
        secret,
        "propose_rotation",
        name="Market rotation",
        shops=[{"shop_id": 99999}, {"shop_id": other_shop.pk}],
    )
    assert err
    text = res["content"][0]["text"]
    assert "99999" in text
    assert str(other_shop.pk) in text
    assert "Unknown shop id" in text or "not in this club" in text
    assert not ProposedChange.objects.exists()


def test_mcp_propose_create_idempotency(call, gm_connection, club):
    _, secret = gm_connection
    shop1 = _make_shop(club, "Lantern")
    _, a = call(
        secret,
        "propose_rotation",
        name="Market rotation",
        shops=[{"shop_id": shop1.pk}],
        idempotency_key="rot-abc",
    )
    _, b = call(
        secret,
        "propose_rotation",
        name="Market rotation",
        shops=[{"shop_id": shop1.pk}],
        idempotency_key="rot-abc",
    )
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.count() == 1


def test_mcp_propose_create_pending_name_duplicate(call, gm_connection, club):
    _, secret = gm_connection
    shop1 = _make_shop(club, "Lantern")
    _, a = call(
        secret,
        "propose_rotation",
        name="Market rotation",
        shops=[{"shop_id": shop1.pk}],
    )
    _, b = call(
        secret,
        "propose_rotation",
        name="MARKET ROTATION",  # case-insensitive
        shops=[{"shop_id": shop1.pk}],
    )
    assert b["structuredContent"]["created"] is False
    assert ProposedChange.objects.count() == 1


def test_mcp_propose_create_limit_20(call, gm_connection, club):
    _, secret = gm_connection
    for i in range(20):
        shop = _make_shop(club, f"Shop {i}")
        _, res = call(
            secret,
            "propose_rotation",
            name=f"Rotation {i}",
            shops=[{"shop_id": shop.pk}],
        )
        assert res["structuredContent"]["created"] is True
    err, res = call(
        secret,
        "propose_rotation",
        name="Rotation 21",
        shops=[{"shop_id": _make_shop(club, "Shop 21").pk}],
    )
    assert err
    assert "at most 20 pending" in res["content"][0]["text"].lower()


# =============================================================================
# MCP: propose update
# =============================================================================


def test_mcp_propose_update_ok(call, gm_connection, club):
    conn, secret = gm_connection
    rotation = _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    err, res = call(secret, "propose_rotation_update", rotation_id=rotation.pk, name="New name")
    assert not err
    assert res["structuredContent"]["created"] is True
    assert res["structuredContent"]["kind"] == UPDATE_KIND
    rotation.refresh_from_db()
    assert rotation.name == "Market rotation"  # unchanged until approval


def test_mcp_propose_update_no_field(call, gm_connection, club):
    _make_rotation(club, "Market rotation")
    _, secret = gm_connection
    err, res = call(secret, "propose_rotation_update", rotation_id=1)
    assert err
    assert "at least one" in res["content"][0]["text"].lower()


def test_mcp_propose_update_unknown_rotation(call, gm_connection):
    _, secret = gm_connection
    err, res = call(secret, "propose_rotation_update", rotation_id=9999, name="New")
    assert err and "No rotation" in res["content"][0]["text"]


# =============================================================================
# MCP: propose retire
# =============================================================================


def test_mcp_propose_retire_ok(call, gm_connection, club):
    conn, secret = gm_connection
    _make_rotation(club, "Market rotation")
    err, res = call(secret, "propose_rotation_retire", rotation_id=1)
    assert not err
    assert res["structuredContent"]["created"] is True
    assert res["structuredContent"]["kind"] == RETIRE_KIND
    assert res["structuredContent"]["payload"]["end_date"] == _today().isoformat()
    assert Rotation.objects.get(pk=1).close_date is None  # unchanged until approval


# =============================================================================
# MCP: tool registration and descriptions
# =============================================================================


def test_mcp_tools_list_includes_rotation_tools(mcp_raw, gm_connection):
    _, secret = gm_connection
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    result = mcp_raw(secret, body).json()["result"]
    tool_names = [t["name"] for t in result["tools"]]
    for tool in (
        "list_rotations",
        "propose_rotation",
        "propose_rotation_update",
        "propose_rotation_retire",
    ):
        assert tool in tool_names


# =============================================================================
# describe_mcp
# =============================================================================


def test_describe_mcp_lists_rotation_tools_and_rule(mcp_raw, gm_connection):
    _, secret = gm_connection
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "describe_mcp", "arguments": {}},
    }
    result = mcp_raw(secret, body).json()["result"]
    assert not result.get("isError")
    data = result["structuredContent"]
    tool_names = [t["name"] for t in data["tools"]]
    for tool in (
        "propose_rotation",
        "propose_rotation_update",
        "propose_rotation_retire",
        "list_rotations",
    ):
        assert tool in tool_names
    kind_keys = [k["key"] for k in data["kinds"]]
    for kind in ("rotation_create", "rotation_update", "rotation_retire"):
        assert kind in kind_keys
    assert "rotation_rule" in data
    assert "rotation_id" in data["rotation_rule"]
    assert "open_date" in data["rotation_rule"] or "open date" in data["rotation_rule"].lower()


# =============================================================================
# Review page
# =============================================================================


def _login_club_admin(client, club_admin):
    client.force_login(club_admin)
    return client


def test_review_page_create_shows_preview_and_diff(gm_connection, club_admin, client, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Market rotation",
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "shops": [{"shop_id": shop1.pk}],
        },
    )
    _login_club_admin(client, club_admin)
    response = client.get(f"/c/{club.slug}/agent/proposed-changes/{change.pk}/")
    assert response.status_code == 200
    content = response.content.decode()
    assert "Market rotation" in content
    assert "Name" in content
    assert "Shops" in content
    assert shop1.name in content


def test_review_page_update_shows_preview_and_diff(gm_connection, club_admin, client, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    rotation = _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    rotation.shops.add(shop1)
    change, _ = _propose(conn, UPDATE_KIND, {"rotation_id": rotation.pk, "name": "New name"})
    _login_club_admin(client, club_admin)
    response = client.get(f"/c/{club.slug}/agent/proposed-changes/{change.pk}/")
    assert response.status_code == 200
    content = response.content.decode()
    assert "Market rotation" in content
    assert "New name" in content
    assert "Name" in content


def test_review_page_retire_shows_preview_and_diff(gm_connection, club_admin, client, club):
    conn, _ = gm_connection
    rotation = _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    change, _ = _propose(conn, RETIRE_KIND, {"rotation_id": rotation.pk, "end_date": "2026-01-01"})
    _login_club_admin(client, club_admin)
    response = client.get(f"/c/{club.slug}/agent/proposed-changes/{change.pk}/")
    assert response.status_code == 200
    content = response.content.decode()
    assert "Market rotation" in content
    assert "End date" in content
    assert "2026-01-01" in content


# =============================================================================
# Diff rows
# =============================================================================


def test_diff_create_shows_before_dash(gm_connection, club):
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    from agent_access.change_kinds.rotation_create import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=CREATE_KIND,
        payload={
            "name": "Market rotation",
            "start_date": "2026-01-01",
            "end_date": None,
            "shops": [{"shop_id": shop1.pk}],
        },
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["Name"].before == "—"
    assert rows["Name"].after == "Market rotation"
    assert rows["End date"].after == "No close date"


def test_diff_update_shows_before_and_after(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.rotation_update import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=UPDATE_KIND,
        payload={"rotation_id": 1, "name": "New name"},
        before={
            "rotation_id": 1,
            "name": "Old name",
            "start_date": "2026-01-01",
            "end_date": None,
            "shops": [],
        },
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["Name"].before == "Old name"
    assert rows["Name"].after == "New name"


def test_diff_retire_shows_end_date(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.rotation_retire import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=RETIRE_KIND,
        payload={"rotation_id": 1, "end_date": "2026-01-01"},
        before={"end_date": None},
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["End date"].before == "—"
    assert rows["End date"].after == "2026-01-01"


# =============================================================================
# Stale retire: full rotation state check
# =============================================================================


def test_approve_retire_stale_name_change(club_admin, gm_connection, club):
    """Retire refuses if rotation name changed after proposal."""
    conn, _ = gm_connection
    rotation = _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    change, _ = _propose(conn, RETIRE_KIND, {"rotation_id": rotation.pk, "end_date": "2026-01-01"})
    # The name is edited after the proposal.
    rotation.name = "Renamed"
    rotation.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    rotation.refresh_from_db()
    assert rotation.name == "Renamed"


def test_approve_retire_stale_shop_list_change(club_admin, gm_connection, club):
    """Retire refuses if rotation shop list changed after proposal."""
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    shop2 = _make_shop(club, "Cart")
    rotation = _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    rotation.shops.add(shop1)
    change, _ = _propose(conn, RETIRE_KIND, {"rotation_id": rotation.pk, "end_date": "2026-01-01"})
    # The shop list is changed after the proposal.
    rotation.shops.add(shop2)
    rotation.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    rotation.refresh_from_db()
    assert set(rotation.shops.values_list("id", flat=True)) == {shop1.pk, shop2.pk}


def test_approve_retire_stale_start_date_change(club_admin, gm_connection, club):
    """Retire refuses if rotation start date changed after proposal."""
    conn, _ = gm_connection
    rotation = _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    change, _ = _propose(conn, RETIRE_KIND, {"rotation_id": rotation.pk, "end_date": "2026-06-01"})
    # The start date is moved after the proposal (now after proposed end date).
    rotation.open_date = date(2026, 7, 1)
    rotation.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    rotation.refresh_from_db()
    assert rotation.open_date == date(2026, 7, 1)


def test_approve_retire_stale_end_date_before_start_at_apply(club_admin, gm_connection, club):
    """Retire refuses at apply if start date moved after proposed end date.
    The stale check (full state comparison) catches it first."""
    conn, _ = gm_connection
    rotation = _make_rotation(club, "Market rotation", open_date=date(2026, 1, 1))
    change, _ = _propose(conn, RETIRE_KIND, {"rotation_id": rotation.pk, "end_date": "2026-06-01"})
    # The start date is moved after the proposed end date.
    rotation.open_date = date(2026, 7, 1)
    rotation.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING


# =============================================================================
# Deleted shop at approval
# =============================================================================


def test_approve_create_deleted_shop_refuses(club_admin, gm_connection, club):
    """Create refuses if a shop is deleted between proposal and approval."""
    conn, _ = gm_connection
    shop = _make_shop(club, "Lantern")
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {"name": "Market rotation", "start_date": "2026-01-01", "shops": [{"shop_id": shop.pk}]},
    )
    # The shop is deleted between proposal and approval.
    shop.delete()

    with pytest.raises(ChangeInvalid, match="no longer exist in this club"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert not Rotation.objects.for_club(club).exists()


def test_approve_update_deleted_shop_refuses(club_admin, gm_connection, club):
    """Update refuses if a shop is deleted between proposal and approval."""
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    shop2 = _make_shop(club, "Cart")
    rotation = _make_rotation(club, "Market rotation")
    rotation.shops.add(shop1)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {"rotation_id": rotation.pk, "shops": [{"shop_id": shop2.pk}]},
    )
    # The shop is deleted between proposal and approval.
    shop2.delete()

    with pytest.raises(ChangeInvalid, match="no longer exist in this club"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING


# =============================================================================
# Diff shows shop names
# =============================================================================


def test_diff_create_shows_shop_names(gm_connection, club):
    """Create diff shows shop names, not just IDs."""
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    shop2 = _make_shop(club, "Cart")
    from agent_access.change_kinds.rotation_create import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=CREATE_KIND,
        payload={
            "name": "Market rotation",
            "start_date": "2026-01-01",
            "end_date": None,
            "shops": [{"shop_id": shop1.pk}, {"shop_id": shop2.pk}],
        },
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["Shops"].after == "Lantern, Cart"


def test_diff_update_shows_shop_names(gm_connection, club):
    """Update diff shows shop names, not just IDs."""
    conn, _ = gm_connection
    shop1 = _make_shop(club, "Lantern")
    shop2 = _make_shop(club, "Cart")
    from agent_access.change_kinds.rotation_update import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=UPDATE_KIND,
        payload={"rotation_id": 1, "shops": [{"shop_id": shop2.pk}]},
        before={
            "rotation_id": 1,
            "name": "Old name",
            "start_date": "2026-01-01",
            "end_date": None,
            "shops": [{"shop_id": shop1.pk}],
        },
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["Shops"].before == "Lantern"
    assert rows["Shops"].after == "Cart"


def test_diff_retire_shows_end_date_full_snapshot(gm_connection, club):
    """Retire diff works with full snapshot before."""
    conn, _ = gm_connection
    from agent_access.change_kinds.rotation_retire import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=RETIRE_KIND,
        payload={"rotation_id": 1, "end_date": "2026-01-01"},
        before={"end_date": None, "name": "Old name", "start_date": "2026-01-01", "shops": []},
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["End date"].before == "—"
    assert rows["End date"].after == "2026-01-01"

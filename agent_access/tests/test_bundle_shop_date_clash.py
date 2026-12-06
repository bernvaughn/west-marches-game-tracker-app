"""Tests for the shop-dates vs rotation clash rule (A40 part 2).

A bundle shop with start_date or end_date plus a rotation child that lists
that shop by shop_ref is refused, with a message that names both. The check
runs in bundle.validate, so it covers propose (dry run) and
update_pending_proposal.
"""

from datetime import date

import pytest

from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.models import ProposedChange
from agent_access.services.pending_update import PendingUpdateError, update_pending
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


def _shop(temp_id, name, start_date=None, end_date=None):
    payload = {"name": name, "sell_percent": 100, "buy_percent": 50}
    if start_date is not None:
        payload["start_date"] = start_date
    if end_date is not None:
        payload["end_date"] = end_date
    return {"temp_id": temp_id, "kind": "shop_create", "payload": payload}


def _rotation(temp_id, name, shops, start_date="2026-06-01"):
    return {
        "temp_id": temp_id,
        "kind": "rotation_create",
        "payload": {"name": name, "start_date": start_date, "shops": shops},
    }


def _propose_bundle(gm_connection, children=None, name="Clash bundle"):
    conn, _ = gm_connection
    return propose_bundle_svc(conn, children or [], name=name)


class TestClashRefused:
    def test_start_date_shop_plus_rotation_listing_it(self, gm_connection, club):
        today = date.today().isoformat()
        children = [
            _shop("$shop1", "Winter Market", start_date=today),
            _rotation("$rotation", "Winter season", [{"shop_ref": "$shop1"}]),
        ]
        with pytest.raises(ChangeInvalid) as exc:
            _propose_bundle(gm_connection, children)
        assert exc.value.errors
        assert "$rotation.shops[0]" in exc.value.errors
        msg = exc.value.errors["$rotation.shops[0]"]
        assert "$shop1" in msg
        assert "Winter Market" in msg
        assert "$rotation" in msg
        assert Shop.objects.for_club(club).count() == 0
        assert Rotation.objects.for_club(club).count() == 0

    def test_end_date_only_shop_plus_rotation_listing_it(self, gm_connection, club):
        today = date.today().isoformat()
        children = [
            _shop("$shop1", "Winter Market", end_date=today),
            _rotation("$rotation", "Winter season", [{"shop_ref": "$shop1"}]),
        ]
        with pytest.raises(ChangeInvalid) as exc:
            _propose_bundle(gm_connection, children)
        assert exc.value.errors
        assert "$rotation.shops[0]" in exc.value.errors
        assert "$shop1.end_date" in exc.value.errors
        assert Shop.objects.for_club(club).count() == 0
        assert Rotation.objects.for_club(club).count() == 0


class TestNoClash:
    def test_dated_shop_plus_rotation_listing_a_different_shop(self, gm_connection, club):
        today = date.today().isoformat()
        children = [
            _shop("$shop1", "Winter Market", start_date=today),
            _shop("$shop2", "Other Shop"),
            _rotation("$rotation", "Winter season", [{"shop_ref": "$shop2"}]),
        ]
        change, _ = _propose_bundle(gm_connection, children)
        assert change.status == ProposedChange.Status.PENDING
        assert change.children.count() == 3
        assert Shop.objects.for_club(club).count() == 0

    def test_undated_shop_plus_rotation_is_allowed(self, gm_connection, club):
        children = [
            _shop("$shop1", "Winter Market"),
            _rotation("$rotation", "Winter season", [{"shop_ref": "$shop1"}]),
        ]
        change, _ = _propose_bundle(gm_connection, children)
        assert change.status == ProposedChange.Status.PENDING

    def test_rotation_listing_dated_shop_by_shop_id_of_existing_shop(self, gm_connection, club):
        today = date.today().isoformat()
        existing = Shop.objects.create(club=club, name="Existing Shop")
        children = [
            _shop("$shop1", "Winter Market", start_date=today),
            _rotation("$rotation", "Winter season", [{"shop_id": existing.pk}]),
        ]
        change, _ = _propose_bundle(gm_connection, children)
        assert change.status == ProposedChange.Status.PENDING


class TestFlatAndNativeFormats:
    def test_flat_format_is_refused(self, gm_connection, club):
        today = date.today().isoformat()
        raw = {
            "shops": [{"temp_id": "$shop1", "name": "Winter Market", "start_date": today}],
            "rotation": {
                "temp_id": "$rotation",
                "name": "Winter season",
                "start_date": today,
                "shops": [{"shop_ref": "$shop1"}],
            },
        }
        with pytest.raises(ChangeInvalid) as exc:
            get_kind("bundle").validate(club, raw)
        assert "$rotation.shops[0]" in exc.value.errors
        assert Shop.objects.for_club(club).count() == 0

    def test_native_children_format_is_refused(self, gm_connection, club):
        today = date.today().isoformat()
        children = [
            _shop("$shop1", "Winter Market", start_date=today),
            _rotation("$rotation", "Winter season", [{"shop_ref": "$shop1"}]),
        ]
        with pytest.raises(ChangeInvalid) as exc:
            get_kind("bundle").validate(club, {"children": children})
        assert "$rotation.shops[0]" in exc.value.errors


class TestAllProblemsAtOnce:
    def test_clash_plus_another_child_error(self, gm_connection, club):
        today = date.today().isoformat()
        children = [
            _shop("$shop1", "Winter Market", start_date=today),
            {"temp_id": "$shop2", "kind": "shop_create", "payload": {"name": "X", "bogus": 1}},
            _rotation("$rotation", "Winter season", [{"shop_ref": "$shop1"}]),
        ]
        with pytest.raises(ChangeInvalid) as exc:
            _propose_bundle(gm_connection, children)
        assert exc.value.errors
        assert "$rotation.shops[0]" in exc.value.errors
        assert "$shop2" in exc.value.errors


class TestProposeWritesNothing:
    def test_propose_bundle_raises_and_writes_nothing(self, gm_connection, club):
        before = ProposedChange.objects.count()
        today = date.today().isoformat()
        children = [
            _shop("$shop1", "Winter Market", start_date=today),
            _rotation("$rotation", "Winter season", [{"shop_ref": "$shop1"}]),
        ]
        with pytest.raises(ChangeInvalid):
            _propose_bundle(gm_connection, children)
        assert ProposedChange.objects.count() == before
        assert Shop.objects.for_club(club).count() == 0
        assert Rotation.objects.for_club(club).count() == 0


class TestUpdatePending:
    def test_update_pending_adding_dates_clashes(self, gm_connection, club):
        conn, _ = gm_connection
        change, _ = _propose_bundle(
            gm_connection,
            [
                _shop("$shop1", "Winter Market"),
                _rotation("$rotation", "Winter season", [{"shop_ref": "$shop1"}]),
            ],
        )
        stored = list(change.children.order_by("id").values_list("temp_id", "payload"))

        with pytest.raises(PendingUpdateError) as exc:
            update_pending(
                connection=conn,
                change_id=change.pk,
                raw_payload={
                    "shops": [
                        {
                            "temp_id": "$shop1",
                            "name": "Winter Market",
                            "start_date": "2026-06-01",
                        }
                    ],
                    "rotation": {
                        "temp_id": "$rotation",
                        "name": "Winter season",
                        "start_date": "2026-06-01",
                        "shops": [{"shop_ref": "$shop1"}],
                    },
                },
                note="",
            )
        assert exc.value.errors
        assert "$rotation.shops[0]" in exc.value.errors

        # Stored children unchanged.
        change.refresh_from_db()
        assert list(change.children.order_by("id").values_list("temp_id", "payload")) == stored
        assert Shop.objects.for_club(club).count() == 0


class TestMcpValidate:
    def test_mcp_validate_returns_clash_error(self, call, gm_connection, club):
        _, secret = gm_connection
        today = date.today().isoformat()
        err, res = call(
            secret,
            "validate",
            kind="bundle",
            payload={
                "children": [
                    _shop("$shop1", "Winter Market", start_date=today),
                    _rotation("$rotation", "Winter season", [{"shop_ref": "$shop1"}]),
                ]
            },
        )
        assert not err, res
        structured = res["structuredContent"]
        assert structured["valid"] is False
        assert any("$rotation.shops[0]" in e for e in structured["errors"]), structured["errors"]
        assert Shop.objects.for_club(club).count() == 0
        assert Rotation.objects.for_club(club).count() == 0

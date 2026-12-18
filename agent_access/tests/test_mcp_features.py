"""MCP tools respect the per-club feature toggles (stories A60, A61).

describe_mcp lists only enabled tools and names the off features. A call to a
disabled tool raises ToolError naming the feature. Proposals, award lines and
bundle parts of an off feature are refused; validate reports it. Pending
proposals of an off feature wait and show as "feature off".
"""

import pytest
from django.urls import reverse

from agent_access.change_kinds import ChangeNotApplicable
from agent_access.mcp.tools_batches import LINE_FEATURES
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, reject
from agent_access.services.pending_update import PendingUpdateError, update_pending

pytestmark = [pytest.mark.django_db]

ALL_NINE = (
    "shops",
    "quests",
    "downtime",
    "map",
    "sessions",
    "stats",
    "newsletter",
    "pets",
    "graveyard",
)


def _all_off(club_features_off, club):
    club_features_off(club, *ALL_NINE)


def _structured(call, secret, tool, **arguments):
    err, res = call(secret, tool, **arguments)
    return err, res.get("structuredContent", res)


_TOOL_NAMES = (
    "whoami",
    "list_characters",
    "search_items",
    "get_item",
    "propose_item",
    "list_shops",
    "get_shop",
    "propose_shop",
    "propose_shop_stock",
    "list_rotations",
    "propose_rotation",
    "propose_rotation_update",
    "propose_rotation_retire",
    "list_quests",
    "get_quest",
    "propose_quest",
    "propose_quest_update",
    "propose_quest_retire",
    "list_downtime_actions",
    "get_downtime_action",
    "propose_downtime_action",
    "list_maps",
    "get_map_terrain",
    "propose_bundle",
    "propose_awards",
    "validate",
    "describe_mcp",
    "list_proposed_changes",
    "update_pending_proposal",
)


def _visible_tools(describe_via_mcp, secret):
    """Names from _TOOL_NAMES that describe_mcp answers for with tool=<name>."""
    return {n for n in _TOOL_NAMES if not describe_via_mcp(secret, tool=n)[0]}


def _refused(describe_via_mcp, secret, **arguments):
    err, res = describe_via_mcp(secret, **arguments)
    assert err, arguments
    return res["content"][0]["text"]


class TestDescribeMcp:
    def test_all_on_lists_every_tool_and_kind(self, describe_via_mcp, gm_connection, club):
        _, secret = gm_connection
        err, data = describe_via_mcp(secret)
        assert not err
        tool_names = _visible_tools(describe_via_mcp, secret)
        for name in (
            "whoami",
            "list_characters",
            "search_items",
            "get_item",
            "list_shops",
            "get_shop",
            "propose_shop",
            "propose_shop_stock",
            "list_rotations",
            "propose_rotation",
            "propose_rotation_update",
            "propose_rotation_retire",
            "list_quests",
            "get_quest",
            "propose_quest",
            "propose_quest_update",
            "propose_quest_retire",
            "list_downtime_actions",
            "get_downtime_action",
            "propose_downtime_action",
            "list_maps",
            "get_map_terrain",
            "propose_bundle",
            "propose_awards",
            "validate",
            "list_proposed_changes",
            "update_pending_proposal",
        ):
            assert name in tool_names, name
        kind_keys = {k["key"] for k in data["kinds"]}
        for key in (
            "shop_create",
            "shop_stock_update",
            "rotation_create",
            "rotation_update",
            "rotation_retire",
            "quest_create",
            "downtime_action_create",
            "item_create",
            "bundle",
            "feature_request",
        ):
            assert key in kind_keys, key
        features = {f["key"]: f for f in data["features"]}
        assert [f["key"] for f in data["features"]] == [
            "shops",
            "quests",
            "downtime",
            "map",
            "sessions",
        ]
        assert features["shops"] == {"key": "shops", "label": "Shops", "enabled": True}
        assert features["quests"]["enabled"] is True
        assert features["downtime"]["enabled"] is True
        assert data["features_off_rule"] == ""
        assert describe_via_mcp(secret, topic="downtime")[1]["cost_rule"]
        shops = describe_via_mcp(secret, topic="shops")[1]
        assert shops["rotation_rule"]
        assert shops["shop_dates_rule"]

    def test_shops_off_hides_shop_tools_and_kinds(
        self, describe_via_mcp, gm_connection, club, club_features_off
    ):
        _, secret = gm_connection
        club_features_off(club, "shops")
        err, data = describe_via_mcp(secret)
        assert not err
        tool_names = _visible_tools(describe_via_mcp, secret)
        assert "Shops is turned off" in _refused(describe_via_mcp, secret, tool="propose_shop")
        assert "Shops is turned off" in _refused(describe_via_mcp, secret, topic="shops")
        for name in (
            "list_shops",
            "get_shop",
            "propose_shop",
            "propose_shop_stock",
            "list_rotations",
            "propose_rotation",
            "propose_rotation_update",
            "propose_rotation_retire",
        ):
            assert name not in tool_names, name
        for name in (
            "whoami",
            "list_characters",
            "search_items",
            "get_item",
            "list_quests",
            "get_quest",
            "list_downtime_actions",
            "get_downtime_action",
            "propose_downtime_action",
            "propose_item",
            "validate",
            "describe_mcp",
        ):
            assert name in tool_names, name
        kind_keys = {k["key"] for k in data["kinds"]}
        for key in (
            "shop_create",
            "shop_stock_update",
            "rotation_create",
            "rotation_update",
            "rotation_retire",
        ):
            assert key not in kind_keys, key
        assert "quest_create" in kind_keys
        assert "downtime_action_create" in kind_keys
        assert "item_create" in kind_keys
        features = {f["key"]: f for f in data["features"]}
        assert features["shops"]["enabled"] is False
        assert features["quests"]["enabled"] is True
        assert features["downtime"]["enabled"] is True
        assert "Shops" in data["features_off_rule"]
        err, items = describe_via_mcp(secret, topic="items")
        assert not err and items["price_rule"]
        err, downtime = describe_via_mcp(secret, topic="downtime")
        assert not err and downtime["cost_rule"]  # downtime still on

    def test_all_nine_off_keeps_always_on_tools(
        self, describe_via_mcp, gm_connection, club, club_features_off
    ):
        _, secret = gm_connection
        _all_off(club_features_off, club)
        err, data = describe_via_mcp(secret)
        assert not err
        tool_names = _visible_tools(describe_via_mcp, secret)
        for topic in ("shops", "quests", "downtime", "map"):
            assert "turned off" in _refused(describe_via_mcp, secret, topic=topic)
        for name in (
            "whoami",
            "list_characters",
            "search_items",
            "get_item",
            "propose_item",
            "validate",
            "describe_mcp",
        ):
            assert name in tool_names, name
        for name in (
            "propose_shop",
            "list_quests",
            "list_downtime_actions",
            "propose_downtime_action",
            "list_maps",
            "get_map_terrain",
        ):
            assert name not in tool_names, name
        kind_keys = {k["key"] for k in data["kinds"]}
        assert "item_create" in kind_keys
        assert "bundle" in kind_keys
        assert "feature_request" in kind_keys
        assert "shop_create" not in kind_keys
        assert "quest_create" not in kind_keys
        assert "downtime_action_create" not in kind_keys
        features = {f["key"]: f for f in data["features"]}
        assert all(f["enabled"] is False for f in features.values())
        assert "Shops" in data["features_off_rule"]
        assert "Quests" in data["features_off_rule"]
        assert "Downtime" in data["features_off_rule"]
        assert "Map" in data["features_off_rule"]


class TestToolCallRefusal:
    @pytest.mark.story("A74")
    def test_map_tools_refused_when_map_off(self, call, gm_connection, club, club_features_off):
        _, secret = gm_connection
        club_features_off(club, "map")
        for tool, args in (("list_maps", {}), ("get_map_terrain", {"map_id": 1})):
            err, res = call(secret, tool, **args)
            assert err
            assert "Map" in res["content"][0]["text"]

    def test_propose_shop_refused_when_shops_off(
        self, call, gm_connection, club, club_features_off
    ):
        _, secret = gm_connection
        club_features_off(club, "shops")
        err, res = call(secret, "propose_shop", name="New Shop")
        assert err
        assert "Shops" in res["content"][0]["text"]
        assert ProposedChange.objects.count() == 0

    def test_list_quests_refused_when_quests_off(
        self, call, gm_connection, club, club_features_off
    ):
        _, secret = gm_connection
        club_features_off(club, "quests")
        err, res = call(secret, "list_quests")
        assert err
        assert "Quests" in res["content"][0]["text"]

    def test_propose_downtime_action_refused_when_downtime_off(
        self, call, gm_connection, club, club_features_off
    ):
        _, secret = gm_connection
        club_features_off(club, "downtime")
        err, res = call(secret, "propose_downtime_action", name="Action")
        assert err
        assert "Downtime" in res["content"][0]["text"]

    def test_propose_shop_stock_refused_when_shops_off(
        self, call, gm_connection, club, item, club_features_off
    ):
        _, secret = gm_connection
        from shops.models import Shop

        shop = Shop.objects.create(club=club, name="Shop")
        club_features_off(club, "shops")
        err, res = call(
            secret,
            "propose_shop_stock",
            shop_id=shop.pk,
            lines=[{"action": "add", "item_id": item.pk, "quantity": 2}],
        )
        assert err
        assert "Shops" in res["content"][0]["text"]

    def test_get_quest_refused_when_quests_off(self, call, gm_connection, club, club_features_off):
        from quests.models import Quest

        _, secret = gm_connection
        quest = Quest.objects.create(club=club, name="Q")
        club_features_off(club, "quests")
        err, res = call(secret, "get_quest", quest_id=quest.pk)
        assert err
        assert "Quests" in res["content"][0]["text"]

    def test_list_downtime_actions_refused_when_downtime_off(
        self, call, gm_connection, club, club_features_off
    ):
        _, secret = gm_connection
        club_features_off(club, "downtime")
        err, res = call(secret, "list_downtime_actions")
        assert err
        assert "Downtime" in res["content"][0]["text"]


class TestValidate:
    def test_validate_reports_off_feature(self, call, gm_connection, club, club_features_off):
        _, secret = gm_connection
        club_features_off(club, "quests")
        _, data = _structured(call, secret, "validate", kind="quest_create", payload={"name": "Q"})
        assert data["valid"] is False
        assert any("Quests" in error for error in data["errors"])

    def test_validate_still_works_when_on(self, call, gm_connection, club, club_features_off):
        _, secret = gm_connection
        club_features_off(club, "shops")
        _, data = _structured(
            call, secret, "validate", kind="item_create", payload={"name": "Item", "value_cp": 100}
        )
        assert data["valid"] is True


class TestBundle:
    def test_propose_bundle_off_child_refused_nothing_created(
        self, call, gm_connection, club, club_features_off
    ):
        _, secret = gm_connection
        club_features_off(club, "shops")
        err, res = call(
            secret,
            "propose_bundle",
            items=[{"temp_id": "$rope", "name": "Hemp Rope", "value_cp": 100}],
            shops=[{"temp_id": "$shop1", "name": "The Shop"}],
        )
        assert err
        text = res["content"][0]["text"]
        assert "$shop1" in text
        assert "Shops" in text
        assert ProposedChange.objects.filter(kind="bundle").count() == 0
        assert ProposedChange.objects.filter(kind="shop_create").count() == 0

    def test_propose_bundle_all_children_on_works(self, call, gm_connection, club):
        _, secret = gm_connection
        err, data = _structured(
            call,
            secret,
            "propose_bundle",
            items=[{"temp_id": "$rope", "name": "Hemp Rope", "value_cp": 100}],
            shops=[{"temp_id": "$shop1", "name": "The Shop"}],
        )
        assert not err
        assert data["kind"] == "bundle"
        assert data["created"] is True
        assert ProposedChange.objects.filter(kind="bundle").count() == 1

    def test_bundle_validate_child_off_feature(self, call, gm_connection, club, club_features_off):
        _, secret = gm_connection
        club_features_off(club, "quests")
        _, data = _structured(
            call,
            secret,
            "validate",
            kind="bundle",
            payload={
                "children": [
                    {
                        "temp_id": "$rope",
                        "kind": "item_create",
                        "payload": {"name": "Rope", "value_cp": 10},
                    },
                    {"temp_id": "$q", "kind": "quest_create", "payload": {"name": "The Quest"}},
                ]
            },
        )
        assert data["valid"] is False
        assert any("$q" in error and "Quests" in error for error in data["errors"])
        assert all("$rope" not in error for error in data["errors"])


class TestAwards:
    def test_propose_awards_item_and_coin_lines_work_all_nine_off(
        self, call, gm_connection, club, item, character, club_features_off
    ):
        _, secret = gm_connection
        _all_off(club_features_off, club)
        err, data = _structured(
            call,
            secret,
            "propose_awards",
            idempotency_key="batch-item",
            lines=[{"character_id": character.pk, "item_id": item.pk, "quantity": 1}],
        )
        assert not err
        assert data["created"] is True
        err, data = _structured(
            call,
            secret,
            "propose_awards",
            idempotency_key="batch-coins",
            lines=[{"character_id": character.pk, "coins_cp": 50}],
        )
        assert not err
        assert data["created"] is True

    def test_propose_awards_refuses_patched_line_feature(
        self, monkeypatch, call, gm_connection, club, item, character, club_features_off
    ):
        _, secret = gm_connection
        monkeypatch.setitem(LINE_FEATURES, "coins", "downtime")
        club_features_off(club, "downtime")
        # A coins line is refused and names the line number and the feature.
        err, res = call(
            secret,
            "propose_awards",
            idempotency_key="batch-1",
            lines=[
                {"character_id": character.pk, "item_id": item.pk, "quantity": 1},
                {"character_id": character.pk, "coins_cp": 50},
            ],
        )
        assert err
        text = res["content"][0]["text"]
        assert "Line 2" in text
        assert "Downtime" in text
        # The item line is not applied either (whole batch refused).
        from agent_access.models import ProposedBatch

        assert ProposedBatch.objects.count() == 0
        # An item line still works.
        err, data = _structured(
            call,
            secret,
            "propose_awards",
            idempotency_key="batch-2",
            lines=[{"character_id": character.pk, "item_id": item.pk, "quantity": 1}],
        )
        assert not err


class TestPending:
    def test_pending_proposal_waits_when_feature_turned_off(
        self, call, gm_connection, club, club_admin, club_features_off
    ):
        _, secret = gm_connection
        _, data = _structured(call, secret, "propose_shop", name="Pending Shop", description="d")
        assert data["created"] is True
        change = ProposedChange.objects.get(pk=data["proposed_change_id"])
        assert change.status == ProposedChange.Status.PENDING

        club_features_off(club, "shops")
        change.refresh_from_db()
        assert change.status == ProposedChange.Status.PENDING

        _, data = _structured(call, secret, "list_proposed_changes")
        row = data["proposed_changes"][0]
        assert row["proposed_change_id"] == change.pk
        assert row["feature_off"] is True
        assert row["feature_off_label"] == "Shops"

        # Approve refuses: the change waits, it is not rejected.
        with pytest.raises(ChangeNotApplicable):
            approve(change, club_admin)
        change.refresh_from_db()
        assert change.status == ProposedChange.Status.PENDING

        # Reject still works.
        reject(change, club_admin)
        change.refresh_from_db()
        assert change.status == ProposedChange.Status.REJECTED

        # Turn the feature back on: a new proposal approves fine.
        from accounts.features import set_feature

        set_feature(club, "shops", True)
        _, data = _structured(call, secret, "propose_shop", name="Pending Shop 2")
        change2 = ProposedChange.objects.get(pk=data["proposed_change_id"])
        approve(change2, club_admin)
        change2.refresh_from_db()
        assert change2.status == ProposedChange.Status.APPROVED

    def test_review_pages_show_feature_off(
        self, call, login, club_admin, gm_connection, club, club_features_off
    ):
        _, secret = gm_connection
        _, data = _structured(call, secret, "propose_shop", name="Pending Shop")
        pc_id = data["proposed_change_id"]
        club_features_off(club, "shops")

        admin_client = login(club_admin)
        list_resp = admin_client.get(reverse("agent_access:changes", args=[club.slug]))
        assert "Feature off" in list_resp.content.decode()

        detail_url = reverse("agent_access:change_detail", args=[club.slug, pc_id])
        detail_resp = admin_client.get(detail_url)
        content = detail_resp.content.decode()
        assert "Waiting: Shops is off." in content
        assert f"/agent/proposed-changes/{pc_id}/approve/" not in content
        assert f"/agent/proposed-changes/{pc_id}/reject/" in content

    def test_update_pending_proposal_refused_when_off(
        self, call, gm_connection, club, club_features_off
    ):
        _, secret = gm_connection
        _, data = _structured(call, secret, "propose_shop", name="Pending Shop")
        pc_id = data["proposed_change_id"]
        club_features_off(club, "shops")
        err, res = call(
            secret,
            "update_pending_proposal",
            proposed_change_id=pc_id,
            payload={"name": "Renamed Shop"},
        )
        assert err
        assert "Shops" in res["content"][0]["text"]
        # Service-level refusal, too.
        connection = gm_connection[0]
        with pytest.raises(PendingUpdateError):
            update_pending(connection, pc_id, {"name": "Renamed Shop"})

    def test_bundle_child_approve_refused_when_child_feature_off(
        self, call, gm_connection, club, club_admin, club_features_off
    ):
        _, secret = gm_connection
        # Bundle created while shops is on.
        err, data = _structured(
            call,
            secret,
            "propose_bundle",
            items=[{"temp_id": "$rope", "name": "Hemp Rope", "value_cp": 100}],
            shops=[{"temp_id": "$shop1", "name": "The Shop"}],
        )
        assert not err
        from agent_access.change_kinds.bundle import approve_child as approve_bundle_child

        parent = ProposedChange.objects.get(kind="bundle")
        child = parent.children.get(kind="shop_create")
        assert child.status == ProposedChange.Status.PENDING

        # Turn the feature off: the child waits, it is not approved.
        club_features_off(club, "shops")
        with pytest.raises(ChangeNotApplicable):
            approve_bundle_child(child, club_admin)
        child.refresh_from_db()
        assert child.status == ProposedChange.Status.PENDING


class TestAlwaysOnReads:
    def test_all_nine_off_always_on_tools_work(
        self, call, gm_connection, club, item, character, club_features_off
    ):
        _, secret = gm_connection
        _all_off(club_features_off, club)
        err, data = _structured(call, secret, "whoami")
        assert not err
        assert data["club_slug"] == club.slug
        err, data = _structured(call, secret, "list_characters")
        assert not err
        assert data["characters"][0]["name"] == "Aria"
        err, data = _structured(call, secret, "search_items")
        assert not err
        assert data["items"][0]["name"] == "Rope"
        err, data = _structured(call, secret, "get_item", item_id=item.pk)
        assert not err
        assert data["name"] == item.name
        err, data = _structured(call, secret, "propose_item", name="New Item", value_cp=100)
        assert not err
        assert data["created"] is True

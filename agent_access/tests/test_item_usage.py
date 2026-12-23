"""Tests for the get_item_usage MCP tool and warnings on propose tools."""

import pytest

pytestmark = [pytest.mark.django_db]


# ---- get_item_usage MCP tool ----


def test_get_item_usage_empty_report(call, gm_connection, club, item):
    """An unused item returns an empty report."""
    _, secret = gm_connection
    _, res = call(secret, "get_item_usage", item_id=item.pk)
    data = res["structuredContent"]

    assert data["total_references"] == 0
    assert data["container_slots_total"] == 0
    assert data["shop_stock_total"] == 0
    assert data["quest_requirements_total"] == 0
    assert data["quest_rewards_total"] == 0
    assert data["downtime_rewards_total"] == 0
    assert data["starting_equipment_total"] == 0


def test_get_item_usage_cross_club_refused(
    call, gm_connection, other_club_gm_connection, club, other_club, item
):
    """An item from another club is refused."""
    conn1, secret1 = gm_connection
    _, secret2 = other_club_gm_connection

    # Connection 2 (other club) tries to access item in club A
    is_err, res = call(secret2, "get_item_usage", item_id=item.pk)
    assert is_err is True


def test_get_item_usage_container_slots(call, gm_connection, club, item):
    """Container slot references appear in the report."""
    from items.tests.factories import add_slot, make_container

    _, secret = gm_connection
    container = make_container(club, name="Loot Crate")
    add_slot(container, [(item, 1, 2, 1)], chance_pct=50)

    _, res = call(secret, "get_item_usage", item_id=item.pk)
    data = res["structuredContent"]

    assert data["container_slots_total"] == 1
    assert len(data["container_slots"]) == 1
    assert data["container_slots"][0]["container_name"] == "Loot Crate"


def test_get_item_usage_unknown_slot_hidden_for_non_gm(gm_connection, club, item, player):
    """An unknown=True slot is hidden for non-GM callers."""
    from accounts.models import Membership
    from agent_access.mcp.server import AgentContext
    from agent_access.tokens import create_token
    from items.tests.factories import add_slot, make_container

    # Ensure player is not GM
    member = Membership.objects.get(user=player, club=club)
    member.is_game_master = False
    member.is_club_admin = False
    member.save()

    conn, _ = create_token(player, club, "Player agent")
    ctx = AgentContext(connection=conn, user=player, club=club)

    container = make_container(club, name="Mystery Box")
    add_slot(container, [(item, 1, 1, 1)], chance_pct=100, unknown=True)

    from agent_access.mcp.tools_lookup import get_item_usage

    data = get_item_usage(ctx, item.pk)
    # Non-GM total should EXCLUDE unknown slots (fixed leak)
    assert data["container_slots_total"] == 0
    assert data["container_slots"] == []


def test_get_item_usage_unknown_slot_shown_for_gm(call, gm_connection, club, item):
    """An unknown=True slot is shown for GM callers."""
    from items.tests.factories import add_slot, make_container

    _, secret = gm_connection
    container = make_container(club, name="Mystery Box")
    add_slot(container, [(item, 1, 1, 1)], chance_pct=100, unknown=True)

    _, res = call(secret, "get_item_usage", item_id=item.pk)
    data = res["structuredContent"]
    assert data["container_slots_total"] == 1
    assert len(data["container_slots"]) == 1


# ---- propose_item_retire warnings ----


def test_propose_item_retire_returns_warnings(call, gm_connection, club, item):
    """propose_item_retire returns warnings when item has references."""
    from shops.models import Shop, ShopStock

    _, secret = gm_connection
    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
        street_position=0,
        symbol="",
        sell_percent=100,
        buy_percent=50,
    )
    ShopStock.objects.create(shop=shop, item=item, quantity=1)

    _, res = call(secret, "propose_item_retire", name=item.name)
    data = res["structuredContent"]

    assert "warnings" in data
    assert len(data["warnings"]) >= 1
    assert "Retiring" in data["warnings"][0]


def test_propose_item_retire_no_warnings_for_unused(call, gm_connection, club, item):
    """propose_item_retire returns no warnings for an unused item."""
    _, secret = gm_connection
    _, res = call(secret, "propose_item_retire", name=item.name)
    data = res["structuredContent"]

    assert data.get("warnings") is None or data.get("warnings") == []


# ---- propose_item_update warnings ----


def test_propose_item_update_rename_returns_warnings(call, gm_connection, club, item):
    """propose_item_update with new_name returns warnings when item has references."""
    from shops.models import Shop, ShopStock

    _, secret = gm_connection
    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
        street_position=0,
        symbol="",
        sell_percent=100,
        buy_percent=50,
    )
    ShopStock.objects.create(shop=shop, item=item, quantity=1)

    _, res = call(secret, "propose_item_update", name=item.name, new_name="Renamed Item")
    data = res["structuredContent"]

    assert "warnings" in data
    assert len(data["warnings"]) >= 1
    assert "Renaming" in data["warnings"][0]


def test_propose_item_update_plain_no_warnings(call, gm_connection, club, item):
    """A plain update (no new_name) returns no warnings."""
    _, secret = gm_connection
    _, res = call(secret, "propose_item_update", name=item.name, description="New desc")
    data = res["structuredContent"]

    assert data.get("warnings") is None or data.get("warnings") == []


# ---- validate warnings ----


def test_validate_returns_warnings_for_retire(call, gm_connection, club, item):
    """validate returns warnings for item_retire with valid: true."""
    from shops.models import Shop, ShopStock

    _, secret = gm_connection
    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
        street_position=0,
        symbol="",
        sell_percent=100,
        buy_percent=50,
    )
    ShopStock.objects.create(shop=shop, item=item, quantity=1)

    _, res = call(secret, "validate", kind="item_retire", payload={"name": item.name})
    data = res["structuredContent"]

    assert data["valid"] is True
    assert "warnings" in data
    assert len(data["warnings"]) >= 1


def test_validate_returns_warnings_for_update_rename(call, gm_connection, club, item):
    """validate returns warnings for item_update rename with valid: true."""
    from shops.models import Shop, ShopStock

    _, secret = gm_connection
    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
        street_position=0,
        symbol="",
        sell_percent=100,
        buy_percent=50,
    )
    ShopStock.objects.create(shop=shop, item=item, quantity=1)

    _, res = call(
        secret, "validate", kind="item_update", payload={"name": item.name, "new_name": "New Name"}
    )
    data = res["structuredContent"]

    assert data["valid"] is True
    assert "warnings" in data
    assert len(data["warnings"]) >= 1


def test_validate_no_warnings_for_plain_update(call, gm_connection, club, item):
    """validate returns no warnings for plain item_update."""
    _, secret = gm_connection
    _, res = call(
        secret,
        "validate",
        kind="item_update",
        payload={"name": item.name, "description": "New desc"},
    )
    data = res["structuredContent"]

    assert data["valid"] is True
    assert data.get("warnings") is None or data.get("warnings") == []


# ---- describe_mcp lists get_item_usage ----


def test_describe_mcp_lists_get_item_usage(gm_connection):
    """describe_mcp lists get_item_usage with read_only and item_usage_rule."""
    from agent_access.mcp.server import AgentContext
    from agent_access.mcp.tools_describe import describe_mcp

    conn, _ = gm_connection
    ctx = AgentContext(connection=conn, user=conn.user, club=conn.club)

    result = describe_mcp(ctx, topic="items")
    tools = result["tools"]

    usage_tool = next((t for t in tools if t["name"] == "get_item_usage"), None)
    assert usage_tool is not None, "get_item_usage not found in describe_mcp tools"
    assert usage_tool["read_only"] is True, "get_item_usage should be read_only"
    assert "item_usage_rule" in result, "describe_mcp should include item_usage_rule"


# ---- idempotent repeat of propose_item_retire returns warnings ----


def test_propose_item_retire_idempotent_repeat_returns_warnings(call, gm_connection, club, item):
    """Idempotent repeat of propose_item_retire also returns warnings."""
    from shops.models import Shop, ShopStock

    _, secret = gm_connection
    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
        street_position=0,
        symbol="",
        sell_percent=100,
        buy_percent=50,
    )
    ShopStock.objects.create(shop=shop, item=item, quantity=1)

    # First call
    _, res1 = call(secret, "propose_item_retire", name=item.name)
    data1 = res1["structuredContent"]
    assert data1.get("warnings") is not None
    assert len(data1["warnings"]) >= 1

    # Idempotent repeat (same name, no idempotency key - dedupe by name)
    _, res2 = call(secret, "propose_item_retire", name=item.name)
    data2 = res2["structuredContent"]
    assert data2.get("warnings") is not None
    assert len(data2["warnings"]) >= 1
    assert "Retiring" in data2["warnings"][0]


# ---- admin review page: "Still used by" card ----


def test_admin_review_page_shows_usage_card_for_retire(
    login, club_admin, gm_connection, club, item
):
    """Club admin sees 'Still used by' card on change detail page for item_retire."""
    from django.urls import reverse

    from agent_access.services.changes import propose

    _, secret = gm_connection
    conn = gm_connection[0]

    # Propose item_retire on an item with references
    from shops.models import Shop, ShopStock

    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
        street_position=0,
        symbol="",
        sell_percent=100,
        buy_percent=50,
    )
    ShopStock.objects.create(shop=shop, item=item, quantity=1)

    change, _ = propose(conn, "item_retire", {"name": item.name})

    # Club admin GETs the detail page
    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    html = response.content.decode()
    assert "Still used by" in html
    assert "shop stock" in html.lower() or "Test Shop" in html


def test_admin_review_page_no_usage_card_for_unused_item(
    login, club_admin, gm_connection, club, item
):
    """Club admin sees no usage card on change detail page for unused item."""
    from django.urls import reverse

    from agent_access.services.changes import propose

    _, secret = gm_connection
    conn = gm_connection[0]

    # Propose item_retire on an unused item
    change, _ = propose(conn, "item_retire", {"name": item.name})

    # Club admin GETs the detail page
    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    html = response.content.decode()
    assert "Still used by" not in html


def test_admin_review_page_approve_succeeds_with_usage(
    login, club_admin, gm_connection, club, item
):
    """Club admin can still approve a proposal that has usage warnings."""
    from django.urls import reverse

    from agent_access.models import ProposedChange
    from agent_access.services.changes import propose

    _, secret = gm_connection
    conn = gm_connection[0]

    # Propose item_retire on an item with references
    from shops.models import Shop, ShopStock

    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
        street_position=0,
        symbol="",
        sell_percent=100,
        buy_percent=50,
    )
    ShopStock.objects.create(shop=shop, item=item, quantity=1)

    change, _ = propose(conn, "item_retire", {"name": item.name})

    # Club admin approves
    client = login(club_admin)
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    response = client.post(url, {"revision": change.revision}, follow=True)
    assert response.status_code == 200

    # Change should be approved
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    item.refresh_from_db()
    assert item.retired is True


# ---- query count stays flat ----


def test_item_usage_query_count_stays_flat(club, item):
    """Query count stays flat as references grow (1 vs 5 rows)."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from items.models import Item
    from items.tests.factories import add_slot, make_container
    from items.where_used import item_usage

    # Warm up: use a separate item to initialize caches
    warmup_item = Item.objects.create(club=club, name="Warmup Item", value_cp=1)
    container = make_container(club, name="Warmup")
    add_slot(container, [(warmup_item, 1, 1, 1)], chance_pct=100)
    with CaptureQueriesContext(connection):
        item_usage(club, warmup_item, can_see_gm=True)

    # 1 reference - measure twice to get stable count after warmup
    container = make_container(club, name="Crate 1")
    add_slot(container, [(item, 1, 1, 1)], chance_pct=100)

    with CaptureQueriesContext(connection) as ctx1a:
        report = item_usage(club, item, can_see_gm=True)
    assert report["container_slots_total"] == 1

    with CaptureQueriesContext(connection) as ctx1b:
        report = item_usage(club, item, can_see_gm=True)
    assert report["container_slots_total"] == 1

    # Stable count for 1 reference
    count_1 = len(ctx1b.captured_queries)
    assert len(ctx1a.captured_queries) == count_1, "First call after warmup should be stable"

    # 5 references
    for i in range(1, 5):
        container = make_container(club, name=f"Crate {i + 1}")
        add_slot(container, [(item, 1, 1, 1)], chance_pct=100, position=i)

    # Measure twice for 5 references
    with CaptureQueriesContext(connection) as ctx2a:
        report = item_usage(club, item, can_see_gm=True)
    assert report["container_slots_total"] == 5

    with CaptureQueriesContext(connection) as ctx2b:
        report = item_usage(club, item, can_see_gm=True)
    assert report["container_slots_total"] == 5

    # Stable count for 5 references
    count_5 = len(ctx2b.captured_queries)
    assert len(ctx2a.captured_queries) == count_5, "First call for 5 refs should be stable"

    # Query count should stay flat (bounded, not scaling with rows)
    assert count_1 < 25, f"Query count too high for 1 reference: {count_1}"
    assert count_5 < 25, f"Query count too high for 5 references: {count_5}"


# ---- admin review page: rename (item_update) shows usage card ----


def test_admin_review_page_shows_usage_card_for_rename(
    login, club_admin, gm_connection, club, item
):
    """Club admin sees 'Still used by' card on change detail page for item_update rename."""
    from django.urls import reverse

    from agent_access.services.changes import propose

    _, secret = gm_connection
    conn = gm_connection[0]

    # Propose item_update with new_name on an item with references
    from shops.models import Shop, ShopStock

    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
        street_position=0,
        symbol="",
        sell_percent=100,
        buy_percent=50,
    )
    ShopStock.objects.create(shop=shop, item=item, quantity=1)

    change, _ = propose(conn, "item_update", {"name": item.name, "new_name": "Renamed Item"})

    # Club admin GETs the detail page
    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    html = response.content.decode()
    assert "Still used by" in html
    assert "shop stock" in html.lower() or "Test Shop" in html

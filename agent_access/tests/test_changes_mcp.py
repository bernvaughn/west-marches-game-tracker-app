import pytest

from agent_access.models import ProposedChange
from shops.models import Shop, ShopStock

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


# --- list_shops / get_shop ---


def test_list_shops_only_this_club(call, gm_connection, other_club_gm_connection, club, other_club):
    Shop.objects.create(club=club, name="Shop A")
    Shop.objects.create(club=club, name="Shop B")
    Shop.objects.create(club=other_club, name="Shop Z")
    _, res = call(gm_connection[1], "list_shops")
    assert [s["name"] for s in res["structuredContent"]["shops"]] == ["Shop A", "Shop B"]
    _, res = call(other_club_gm_connection[1], "list_shops")
    assert [s["name"] for s in res["structuredContent"]["shops"]] == ["Shop Z"]


def test_get_shop_includes_stock(call, gm_connection, club, item):
    shop = Shop.objects.create(club=club, name="Test Shop", sell_percent=120, buy_percent=60)
    ShopStock.objects.create(shop=shop, item=item, quantity=10, bundle_units=1)
    ShopStock.objects.create(shop=shop, item=item, quantity=5, bundle_units=2, sell_percent=150)
    _, res = call(gm_connection[1], "get_shop", shop_id=shop.pk)
    data = res["structuredContent"]
    assert data["shop_id"] == shop.pk
    assert data["sell_percent"] == 120
    assert data["buy_percent"] == 60
    assert len(data["stock"]) == 2
    s0, s1 = data["stock"][0], data["stock"][1]
    assert s0["item_id"] == item.pk and s0["item_name"] == "Rope"
    assert s0["quantity"] == 10 and s0["bundle_units"] == 1 and s0["sell_percent"] is None
    assert s1["quantity"] == 5 and s1["bundle_units"] == 2 and s1["sell_percent"] == 150


def test_get_shop_other_club_error(call, gm_connection, other_club):
    shop = Shop.objects.create(club=other_club, name="Other Shop")
    err, res = call(gm_connection[1], "get_shop", shop_id=shop.pk)
    assert err and f"No shop with id {shop.pk} in this club." in res["content"][0]["text"]


def test_get_shop_unknown_error(call, gm_connection):
    err, res = call(gm_connection[1], "get_shop", shop_id=9999)
    assert err and "No shop with id 9999 in this club." in res["content"][0]["text"]


# --- propose_shop basic ---


def test_propose_shop_ok(call, gm_connection, club):
    conn, secret = gm_connection
    before = Shop.objects.count()
    err, res = call(secret, "propose_shop", name="New Shop", description="A shop", note="please")
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert data["kind"] == "shop_create"
    assert data["status"] == "pending"
    assert data["payload"]["name"] == "New Shop"
    assert data["payload"]["description"] == "A shop"
    assert data["proposed_change_id"] == ProposedChange.objects.get().pk
    assert Shop.objects.count() == before  # No Shop row created


def test_propose_shop_defaults_filled(call, gm_connection):
    _, secret = gm_connection
    _, res = call(secret, "propose_shop", name="Minimal")
    data = res["structuredContent"]
    p = data["payload"]
    assert p["name"] == "Minimal"
    assert p["color"] == "parchment"
    assert p["silhouette"] == "hooded_trader"
    assert p["building"] == "general_store"
    assert p["street_position"] == 0
    assert p["sell_percent"] == 100
    assert p["buy_percent"] == 50


def test_propose_shop_no_shop_row_created(call, gm_connection):
    _, secret = gm_connection
    before = Shop.objects.count()
    before_stock = ShopStock.objects.count()
    _, _ = call(secret, "propose_shop", name="Shop 1")
    _, _ = call(secret, "propose_shop", name="Shop 2")
    _, _ = call(secret, "propose_shop", name="Shop 1")  # duplicate pending
    assert Shop.objects.count() == before
    assert ShopStock.objects.count() == before_stock


# --- validation errors ---


@pytest.mark.parametrize(
    "args,expected",
    [
        ({"name": "  "}, "name is required"),
        ({"name": "x" * 201}, "name must be at most 200"),
        ({"name": "a", "description": "x" * 5001}, "description must be at most 5000"),
        (
            {"name": "a", "keeper_description": "x" * 5001},
            "keeper_description must be at most 5000",
        ),
        ({"name": "a", "note": "x" * 2001}, "note must be at most 2000"),
        ({"name": "a", "color": "invalid"}, "invalid"),
        ({"name": "a", "sell_percent": 1001}, "sell_percent"),
        ({"name": "a", "buy_percent": -1}, "buy_percent"),
    ],
)
def test_propose_shop_validation_errors(call, gm_connection, args, expected):
    _, secret = gm_connection
    err, res = call(secret, "propose_shop", **args)
    assert err
    assert expected.lower() in res["content"][0]["text"].lower()
    assert not ProposedChange.objects.exists()


def test_propose_shop_name_clash_with_existing_shop(call, gm_connection, club):
    Shop.objects.create(club=club, name="Existing Shop")
    _, secret = gm_connection
    err, res = call(secret, "propose_shop", name="EXISTING SHOP")
    assert err
    assert "already exists" in res["content"][0]["text"].lower()
    assert "id=" in res["content"][0]["text"]


def test_propose_shop_same_name_other_club_allowed(call, gm_connection, other_club):
    Shop.objects.create(club=other_club, name="Same Name")
    _, secret = gm_connection
    err, _ = call(secret, "propose_shop", name="Same Name")
    assert not err


# --- idempotency ---


def test_propose_shop_idempotency_same_key(call, gm_connection):
    conn, secret = gm_connection
    _, a = call(secret, "propose_shop", name="Shop", idempotency_key="abc123")
    _, b = call(secret, "propose_shop", name="Shop", idempotency_key="abc123")
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.count() == 1


def test_propose_shop_idempotency_different_connection(
    call, gm_connection, other_club_gm_connection
):
    _, secret1 = gm_connection
    _, secret2 = other_club_gm_connection
    _, a = call(secret1, "propose_shop", name="Shop", idempotency_key="same-key")
    _, b = call(secret2, "propose_shop", name="Shop", idempotency_key="same-key")
    assert a["structuredContent"]["created"] is True
    assert b["structuredContent"]["created"] is True
    assert (
        a["structuredContent"]["proposed_change_id"] != b["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.count() == 2


# --- repeated pending name ---


def test_propose_shop_repeated_pending_name_different_case(call, gm_connection):
    _, secret = gm_connection
    _, a = call(secret, "propose_shop", name="Shop One")
    _, b = call(secret, "propose_shop", name="SHOP ONE", description="diff")
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.count() == 1


def test_propose_shop_decided_name_can_repropose(call, gm_connection, club):
    _, secret = gm_connection
    # Create a rejected proposal
    ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="shop_create",
        payload={"name": "Rejected Shop"},
        status=ProposedChange.Status.REJECTED,
    )
    err, res = call(secret, "propose_shop", name="Rejected Shop")
    assert not err
    assert res["structuredContent"]["created"] is True
    assert (
        ProposedChange.objects.filter(status="pending", payload__name="Rejected Shop").count() == 1
    )


# --- limit ---


def test_propose_shop_limit_20_pending(call, gm_connection):
    _, secret = gm_connection
    for i in range(20):
        _, res = call(secret, "propose_shop", name=f"Shop {i}")
        assert res["structuredContent"]["created"] is True
    err, res = call(secret, "propose_shop", name="Shop 21")
    assert err
    assert "at most 20 pending" in res["content"][0]["text"].lower()


def test_propose_shop_limit_repeat_at_cap(call, gm_connection):
    _, secret = gm_connection
    for i in range(20):
        call(secret, "propose_shop", name=f"Shop {i}")
    # Repeat one of them - should still return created: false
    _, res = call(secret, "propose_shop", name="Shop 5")
    assert res["structuredContent"]["created"] is False
    assert ProposedChange.objects.count() == 20


def test_propose_shop_limit_other_connection_unaffected(
    call, gm_connection, other_club_gm_connection
):
    _, secret1 = gm_connection
    _, secret2 = other_club_gm_connection
    for i in range(20):
        call(secret1, "propose_shop", name=f"Shop {i}")
    # Other connection can still propose
    _, res = call(secret2, "propose_shop", name="Other Shop")
    assert res["structuredContent"]["created"] is True


# --- over the MCP endpoint ---


def test_mcp_tools_list_includes_shop_tools(mcp_raw, gm_connection):
    """Verify the three tools are registered and ctx is not in propose_shop input schema."""
    _, secret = gm_connection
    # List tools
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    result = mcp_raw(secret, body, headers=H).json()["result"]
    tool_names = [t["name"] for t in result["tools"]]
    assert "list_shops" in tool_names
    assert "get_shop" in tool_names
    assert "propose_shop" in tool_names

    # Check propose_shop schema doesn't include ctx
    propose_tool = next(t for t in result["tools"] if t["name"] == "propose_shop")
    props = propose_tool.get("inputSchema", {}).get("properties", {})
    assert "ctx" not in props
    assert "mcp_ctx" not in props


def test_propose_shop_over_endpoint(call, gm_connection):
    """Explicit call through /mcp endpoint for propose_shop."""
    _, secret = gm_connection
    err, res = call(secret, "propose_shop", name="Endpoint Shop")
    assert not err
    assert res["structuredContent"]["created"] is True
    assert res["structuredContent"]["kind"] == "shop_create"

import pytest

from agent_access.models import ProposedChange
from items.models import Item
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
    # Check stock_id is included
    assert "stock_id" in s0 and "stock_id" in s1
    assert isinstance(s0["stock_id"], int) and isinstance(s1["stock_id"], int)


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
    assert "propose_shop_stock" in tool_names

    # Check propose_shop schema doesn't include ctx
    propose_tool = next(t for t in result["tools"] if t["name"] == "propose_shop")
    props = propose_tool.get("inputSchema", {}).get("properties", {})
    assert "ctx" not in props
    assert "mcp_ctx" not in props

    # Check propose_shop_stock schema doesn't include ctx
    propose_stock_tool = next(t for t in result["tools"] if t["name"] == "propose_shop_stock")
    props = propose_stock_tool.get("inputSchema", {}).get("properties", {})
    assert "ctx" not in props
    assert "mcp_ctx" not in props


def test_propose_shop_over_endpoint(call, gm_connection):
    """Explicit call through /mcp endpoint for propose_shop."""
    _, secret = gm_connection
    err, res = call(secret, "propose_shop", name="Endpoint Shop")
    assert not err
    assert res["structuredContent"]["created"] is True
    assert res["structuredContent"]["kind"] == "shop_create"


# =============================================================================
# propose_shop_stock MCP tool tests
# =============================================================================


@pytest.fixture
def stacked_item(club):
    """A stacked item for testing bundle_units > 1."""
    return Item.objects.create(club=club, name="Parchment", is_stacked=True, unit_name="sheet")


def test_propose_shop_stock_add(call, gm_connection, club, stacked_item):
    """Propose adding a stock line to an existing shop."""
    conn, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop", sell_percent=100, buy_percent=50)
    before = ShopStock.objects.filter(shop=shop).count()

    err, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[
            {
                "action": "add",
                "item_id": stacked_item.pk,
                "bundle_units": 1,
                "quantity": 10,
                "sell_percent": 120,
            }
        ],
        note="Add parchment",
    )
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert data["kind"] == "shop_stock_update"
    assert data["status"] == "pending"
    assert data["payload"]["shop_id"] == shop.pk
    assert len(data["payload"]["lines"]) == 1
    assert data["payload"]["lines"][0]["action"] == "add"
    assert data["payload"]["lines"][0]["item_id"] == stacked_item.pk
    assert data["payload"]["lines"][0]["quantity"] == 10
    assert data["payload"]["lines"][0]["sell_percent"] == 120

    # No stock actually created yet
    assert ShopStock.objects.filter(shop=shop).count() == before


def test_propose_shop_stock_change(call, gm_connection, club, item):
    """Propose changing an existing stock line."""
    conn, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(
        shop=shop,
        item=item,
        bundle_units=1,
        quantity=10,
        sell_percent=120,
    )

    err, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[{"action": "change", "stock_id": stock.pk, "quantity": 5, "sell_percent": 150}],
    )
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert data["kind"] == "shop_stock_update"
    assert data["payload"]["lines"][0]["action"] == "change"
    assert data["payload"]["lines"][0]["stock_id"] == stock.pk
    assert data["payload"]["lines"][0]["quantity"] == 5


def test_propose_shop_stock_remove(call, gm_connection, club, item):
    """Propose removing a stock line."""
    conn, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=10)

    err, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[{"action": "remove", "stock_id": stock.pk}],
    )
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert data["kind"] == "shop_stock_update"
    assert data["payload"]["lines"][0]["action"] == "remove"
    assert data["payload"]["lines"][0]["stock_id"] == stock.pk


def test_propose_shop_stock_multiple_actions(call, gm_connection, club, stacked_item, item):
    """Propose multiple actions in one call."""
    conn, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=10)

    err, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[
            {"action": "add", "item_id": stacked_item.pk, "bundle_units": 2, "quantity": 20},
            {"action": "change", "stock_id": stock.pk, "quantity": 15},
        ],
    )
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert len(data["payload"]["lines"]) == 2
    assert data["payload"]["lines"][0]["action"] == "add"
    assert data["payload"]["lines"][1]["action"] == "change"


# --- validation errors ---


@pytest.mark.parametrize(
    "lines,expected",
    [
        ([{"action": "add"}], "requires item_id"),
        ([{"action": "add", "item_id": "not-int"}], "item_id must be an integer"),
        ([{"action": "change"}], "requires stock_id"),
        ([{"action": "change", "stock_id": "not-int"}], "stock_id must be an integer"),
        ([{"action": "remove"}], "requires stock_id"),
        ([{"action": "invalid", "item_id": 1}], "invalid action"),
        ([{"action": "change", "stock_id": 1}], "requires at least one field to change"),
        ([{"action": "add", "item_id": 1, "bundle_units": 0}], "bundle_units must be at least 1"),
        ([{"action": "add", "item_id": 1, "quantity": -1}], "quantity must be 0 or more"),
        (
            [{"action": "add", "item_id": 1, "sell_percent": 1001}],
            "sell_percent must be between 0 and 1000",
        ),
        (
            [{"action": "add", "item_id": 1, "buy_percent": -1}],
            "buy_percent must be between 0 and 1000",
        ),
    ],
)
def test_propose_shop_stock_validation_errors(call, gm_connection, club, lines, expected):
    _, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    err, res = call(secret, "propose_shop_stock", shop_id=shop.pk, lines=lines)
    assert err
    assert expected.lower() in res["content"][0]["text"].lower()


def test_propose_shop_stock_unknown_item(call, gm_connection, club):
    _, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    err, res = call(
        secret, "propose_shop_stock", shop_id=shop.pk, lines=[{"action": "add", "item_id": 9999}]
    )
    assert err
    assert "unknown item" in res["content"][0]["text"].lower()


def test_propose_shop_stock_retired_item(call, gm_connection, club):
    _, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    retired = Item.objects.create(club=club, name="Retired", retired=True)
    err, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[{"action": "add", "item_id": retired.pk}],
    )
    assert err
    assert "retired" in res["content"][0]["text"].lower()


def test_propose_shop_stock_duplicate_in_shop(call, gm_connection, club, item):
    _, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    ShopStock.objects.create(shop=shop, item=item, bundle_units=1)
    err, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[{"action": "add", "item_id": item.pk, "bundle_units": 1}],
    )
    assert err
    assert "already has a bundle" in res["content"][0]["text"].lower()


def test_propose_shop_stock_nonexistent_stock_id(call, gm_connection, club):
    _, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    err, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[{"action": "change", "stock_id": 9999, "quantity": 5}],
    )
    assert err
    assert "stock line 9999 does not exist" in res["content"][0]["text"].lower()


def test_propose_shop_stock_non_stacked_bundle_units(call, gm_connection, club):
    _, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    non_stacked = Item.objects.create(club=club, name="Sword", is_stacked=False)
    err, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[{"action": "add", "item_id": non_stacked.pk, "bundle_units": 2}],
    )
    assert err
    assert "non-stacked items must have bundle size 1" in res["content"][0]["text"].lower()


def test_propose_shop_stock_note_limit(call, gm_connection, club, item):
    _, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    long_note = "x" * 2001
    err, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[{"action": "add", "item_id": item.pk}],
        note=long_note,
    )
    assert err
    assert "note must be at most 2000" in res["content"][0]["text"].lower()


def test_propose_shop_stock_idempotency_key_limit(call, gm_connection, club, item):
    _, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    long_key = "x" * 201
    err, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[{"action": "add", "item_id": item.pk}],
        idempotency_key=long_key,
    )
    assert err
    assert "idempotency_key must be at most 200" in res["content"][0]["text"].lower()


# --- idempotency ---


def test_propose_shop_stock_idempotency(call, gm_connection, club, item):
    conn, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    key = "stock-idempotency-key"
    _, a = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[{"action": "add", "item_id": item.pk}],
        idempotency_key=key,
    )
    _, b = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[{"action": "add", "item_id": item.pk}],
        idempotency_key=key,
    )
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"]
        == (a["structuredContent"]["proposed_change_id"])
    )
    assert ProposedChange.objects.count() == 1


# --- limit ---


def test_propose_shop_stock_limit_20_pending(call, gm_connection, club, stacked_item):
    _, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    for i in range(20):
        _, res = call(
            secret,
            "propose_shop_stock",
            shop_id=shop.pk,
            lines=[{"action": "add", "item_id": stacked_item.pk, "bundle_units": i + 1}],
            idempotency_key=f"key-{i}",
        )
        assert res["structuredContent"]["created"] is True
    # 21st should fail
    err, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[{"action": "add", "item_id": stacked_item.pk, "bundle_units": 99}],
        idempotency_key="key-21",
    )
    assert err
    assert "at most 20 pending" in res["content"][0]["text"].lower()


def test_propose_shop_stock_limit_repeat_at_cap(call, gm_connection, club, stacked_item):
    _, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    for i in range(20):
        call(
            secret,
            "propose_shop_stock",
            shop_id=shop.pk,
            lines=[{"action": "add", "item_id": stacked_item.pk, "bundle_units": i + 1}],
            idempotency_key=f"key-{i}",
        )
    # Repeat one of them - should still return created: false
    _, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[{"action": "add", "item_id": stacked_item.pk, "bundle_units": 5}],
        idempotency_key="key-5",
    )
    assert res["structuredContent"]["created"] is False
    assert ProposedChange.objects.count() == 20


def test_propose_shop_stock_limit_other_connection_unaffected(
    call, gm_connection, other_club_gm_connection, club, other_club, stacked_item
):
    _, secret1 = gm_connection
    _, secret2 = other_club_gm_connection
    # Create a shop in each club
    shop1 = Shop.objects.create(club=club, name="Test Shop")
    shop2 = Shop.objects.create(club=other_club, name="Other Shop")
    # Create a stacked item in the other club
    other_stacked = Item.objects.create(
        club=other_club,
        name="Parchment",
        is_stacked=True,
        unit_name="sheet",
    )
    for i in range(20):
        call(
            secret1,
            "propose_shop_stock",
            shop_id=shop1.pk,
            lines=[{"action": "add", "item_id": stacked_item.pk, "bundle_units": i + 1}],
            idempotency_key=f"key-{i}",
        )
    # Other connection can still propose for its own shop
    _, res = call(
        secret2,
        "propose_shop_stock",
        shop_id=shop2.pk,
        lines=[{"action": "add", "item_id": other_stacked.pk, "bundle_units": 99}],
        idempotency_key="other-key",
    )
    assert res["structuredContent"]["created"] is True


# --- lines limit ---


def test_propose_shop_stock_max_50_lines(call, gm_connection, club, item):
    _, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    lines = [{"action": "add", "item_id": item.pk, "bundle_units": i + 1} for i in range(51)]
    err, res = call(secret, "propose_shop_stock", shop_id=shop.pk, lines=lines)
    assert err
    assert "at most 50 lines" in res["content"][0]["text"].lower()


# --- over the MCP endpoint ---


def test_propose_shop_stock_over_endpoint(call, gm_connection, club, item):
    """Explicit call through /mcp endpoint for propose_shop_stock."""
    _, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    err, res = call(
        secret, "propose_shop_stock", shop_id=shop.pk, lines=[{"action": "add", "item_id": item.pk}]
    )
    assert not err
    assert res["structuredContent"]["created"] is True
    assert res["structuredContent"]["kind"] == "shop_stock_update"


# --- get_shop includes stock_id ---


def test_get_shop_stock_id_in_response(call, gm_connection, club, item):
    """get_shop returns stock_id for each stock line."""
    conn, secret = gm_connection
    shop = Shop.objects.create(club=club, name="Test Shop")
    stock = ShopStock.objects.create(shop=shop, item=item, bundle_units=1, quantity=10)
    _, res = call(secret, "get_shop", shop_id=shop.pk)
    data = res["structuredContent"]
    assert len(data["stock"]) == 1
    assert "stock_id" in data["stock"][0]
    assert data["stock"][0]["stock_id"] == stock.pk

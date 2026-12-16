"""Tests for MCP tools that read and propose shop buy modes and buy lists (story A72)."""

import pytest
from django.urls import reverse

from agent_access.models import ProposedChange
from agent_access.services.changes import approve
from items.models import Item, ItemTag
from shops.models import Shop, ShopBuyEntry, ShopBuyTagEntry

pytestmark = [pytest.mark.django_db, pytest.mark.story("A72")]


@pytest.fixture
def ruby(club):
    return Item.objects.create(club=club, name="Ruby")


@pytest.fixture
def gem(club):
    return ItemTag.objects.create(club=club, name="gem")


@pytest.fixture
def shop(club, ruby, gem):
    shop = Shop.objects.create(club=club, name="Jeweler", buy_mode="whitelist")
    ShopBuyEntry.objects.create(shop=shop, item=ruby, buy_percent=150)
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem, buy_percent=None)
    return shop


def _change(res):
    return ProposedChange.objects.get(pk=res["structuredContent"]["proposed_change_id"])


def _detail(client, club, change):
    return client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))


def test_get_shop_returns_buy_mode_and_list(call, gm_connection, shop, ruby):
    _, secret = gm_connection
    err, res = call(secret, "get_shop", shop_id=shop.pk)
    assert not err
    data = res["structuredContent"]
    assert data["buy_mode"] == "whitelist"
    assert data["buy_list"] == [
        {"item_id": ruby.pk, "item_name": "Ruby", "buy_percent": 150},
        {"tag": "gem", "buy_percent": None},
    ]


def test_list_shops_returns_buy_mode(call, gm_connection, shop):
    _, secret = gm_connection
    err, res = call(secret, "list_shops")
    assert not err
    assert res["structuredContent"]["shops"][0]["buy_mode"] == "whitelist"


def test_propose_shop_with_buy_list_applies(call, gm_connection, club, club_admin, ruby, gem):
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_shop",
        name="Gem Shop",
        buy_mode="whitelist",
        buy_list=[{"item_id": ruby.pk, "buy_percent": 80}, {"tag": "gem"}],
    )
    assert not err
    change = _change(res)
    assert change.payload["buy_mode"] == "whitelist"
    approve(change, club_admin)
    shop = Shop.objects.get(club=club, name="Gem Shop")
    assert shop.buy_mode == "whitelist"
    assert shop.buy_entries.get().buy_percent == 80
    assert shop.buy_tag_entries.get().tag == gem


def test_propose_shop_bad_mode_and_entry_refused_together(call, gm_connection, ruby):
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_shop",
        name="Bad Shop",
        buy_mode="nonsense",
        buy_list=[{"tag": "Nope"}],
    )
    assert err
    text = str(res)
    assert "buy_mode" in text
    assert "Nope" in text


def test_propose_shop_stock_mode_only(call, gm_connection, shop):
    _, secret = gm_connection
    err, res = call(secret, "propose_shop_stock", shop_id=shop.pk, buy_mode="stocked")
    assert not err
    assert _change(res).payload == {"shop_id": shop.pk, "buy_mode": "stocked"}


def test_propose_shop_stock_list_only(call, gm_connection, shop, ruby):
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        buy_list=[{"action": "change", "item_id": ruby.pk, "buy_percent": 90}],
    )
    assert not err
    assert "lines" not in _change(res).payload


def test_propose_shop_stock_needs_one_of_three(call, gm_connection, shop):
    _, secret = gm_connection
    err, res = call(secret, "propose_shop_stock", shop_id=shop.pk)
    assert err
    assert "at least one of lines, buy_mode or buy_list" in str(res)


def test_propose_shop_stock_lines_still_work(call, gm_connection, shop, club):
    _, secret = gm_connection
    rope = Item.objects.create(club=club, name="Rope")
    err, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        lines=[{"action": "add", "item_id": rope.pk}],
    )
    assert not err
    assert _change(res).payload["lines"]


def test_describe_mcp_rule_and_fields(describe_via_mcp, gm_connection):
    _, secret = gm_connection
    err, data = describe_via_mcp(secret, topic="shops")
    assert not err
    assert "whitelist" in data["shop_buy_list_rule"]
    tools = {t["name"]: t for t in data["tools"]}
    fields = {f["name"] for f in tools["propose_shop"]["fields"]}
    assert {"buy_mode", "buy_list"} <= fields
    stock_fields = {f["name"] for f in tools["propose_shop_stock"]["fields"]}
    assert {"buy_mode", "buy_list"} <= stock_fields


def test_describe_mcp_rule_refused_when_shops_off(
    describe_via_mcp, gm_connection, club, club_features_off
):
    _, secret = gm_connection
    club_features_off(club, "shops")
    err, res = describe_via_mcp(secret, topic="shops")
    assert err
    assert "Shops is turned off" in res["content"][0]["text"]


def test_review_page_shop_create_shows_buy_list(call, gm_connection, club, club_admin_client, ruby):
    _, secret = gm_connection
    _, res = call(
        secret,
        "propose_shop",
        name="Gem Shop",
        buy_mode="whitelist",
        buy_list=[{"item_id": ruby.pk, "buy_percent": 80}],
    )
    html = _detail(club_admin_client, club, _change(res)).content.decode()
    assert "Buy mode" in html
    assert "Whitelist" in html or "whitelist" in html.lower()
    assert "Ruby" in html
    assert "80%" in html


def test_review_page_stock_update_shows_buy_list(
    call, gm_connection, club, club_admin_client, shop, ruby
):
    _, secret = gm_connection
    _, res = call(
        secret,
        "propose_shop_stock",
        shop_id=shop.pk,
        buy_mode="stocked",
        buy_list=[{"action": "change", "tag": "gem", "buy_percent": 70}],
    )
    html = _detail(club_admin_client, club, _change(res)).content.decode()
    assert "Buy mode" in html
    assert "gem" in html
    assert "70%" in html
    assert "No stock lines." not in html

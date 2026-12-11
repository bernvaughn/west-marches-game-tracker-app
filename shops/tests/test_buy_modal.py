import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from items.models import Item
from ledger.models import LedgerEntry
from shops.models import ShopStock
from shops.services import sell_price

pytestmark = [pytest.mark.django_db, pytest.mark.story("U33")]
HX = {"HTTP_HX_REQUEST": "true"}


def url(club, shop, stock):
    return reverse("shops:buy", args=[club.slug, shop.pk, stock.pk])


def purchases():
    return LedgerEntry.objects.filter(kind="purchase")


def test_htmx_get_returns_fragment(club, shop, always_open, stock, rich_character, player, login):
    resp = login(player).get(url(club, shop, stock), **HX)
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "<html" not in body
    assert "modal-header" in body
    assert stock.item.name in body
    assert "Buying as <strong>Aria" in body
    assert "Coins before" in body and "Coins after" in body
    assert 'name="quantity"' in body
    assert "HX-Request" in resp["Vary"]


def test_htmx_get_quantity_recomputes(
    club, shop, always_open, stock, rich_character, player, login
):
    one = login(player).get(url(club, shop, stock), **HX).content.decode()
    two = login(player).get(url(club, shop, stock) + "?quantity=2", **HX).content.decode()
    assert one != two
    assert 'value="2"' in two


def test_plain_get_is_full_page(club, shop, always_open, stock, rich_character, player, login):
    body = login(player).get(url(club, shop, stock)).content.decode()
    assert "<html" in body
    assert "Buying as <strong>Aria" in body


def test_htmx_confirm_closes_modal_and_refreshes(
    club, shop, always_open, stock, rich_character, player, login
):
    resp = login(player).post(url(club, shop, stock), {"quantity": 1}, **HX)
    assert resp.status_code == 204
    assert resp["HX-Redirect"] == reverse("shops:detail", args=[club.slug, shop.pk])
    assert purchases().count() == 1
    stock.refresh_from_db()
    assert stock.quantity == 1


@pytest.mark.story("U33")
def test_htmx_buy_message_shown_after_redirect(
    club, shop, always_open, stock, rich_character, player, login
):
    c = login(player)
    resp = c.post(url(club, shop, stock), {"quantity": 1}, **HX)
    assert "Bought" in c.get(resp["HX-Redirect"]).content.decode()


def test_plain_post_redirects(club, shop, always_open, stock, rich_character, player, login):
    resp = login(player).post(url(club, shop, stock), {"quantity": 1})
    assert resp.status_code == 302


def test_already_sold_rerenders(club, shop, always_open, stock, rich_character, player, login):
    stock.quantity = 0
    stock.save()
    resp = login(player).post(url(club, shop, stock), {"quantity": 1}, **HX)
    assert resp.status_code == 200
    assert "Already sold" in resp.content.decode()
    assert purchases().count() == 0


def test_cannot_afford_rerenders(club, shop, always_open, stock, character, player, login):
    resp = login(player).post(url(club, shop, stock), {"quantity": 1}, **HX)
    assert resp.status_code == 200
    assert "cannot afford" in resp.content.decode()
    assert purchases().count() == 0
    stock.refresh_from_db()
    assert stock.quantity == 2


def test_no_character_no_submit(club, shop, always_open, stock, player, login):
    body = login(player).get(url(club, shop, stock), **HX).content.decode()
    assert "You have no character in this club." in body
    assert 'type="submit"' not in body


def test_cross_club_isolation(club, shop, always_open, stock, other_club, login):
    outsider = get_user_model().objects.create_user(
        "out@example.com", password="pw", display_name="Out"
    )
    resp = login(outsider).get(url(club, shop, stock), **HX)
    assert resp.status_code == 404
    assert stock.item.name not in resp.content.decode()


def test_stock_buy_link_and_trigger(club, shop, always_open, stock, rich_character, player, login):
    body = login(player).get(reverse("shops:detail", args=[club.slug, shop.pk])).content.decode()
    assert f'href="{url(club, shop, stock)}"' in body
    assert f'hx-get="{url(club, shop, stock)}"' in body
    assert "data-app-modal" in body
    assert "shopStockChanged from:body" in body


@pytest.mark.story("U33")
def test_buy_modal_shows_base_value(club, shop, always_open, stock, rich_character, player, login):
    body = login(player).get(url(club, shop, stock), **HX).content.decode()
    assert "Base value" in body
    assert "1 gp" in body  # item.value_cp == 100 cp


@pytest.mark.story("U33")
def test_buy_modal_shows_shop_sell_percent(
    club, shop, always_open, stock, rich_character, player, login
):
    body = login(player).get(url(club, shop, stock), **HX).content.decode()
    assert "Shop sell %" in body
    assert "100%" in body  # shop default sell_percent


@pytest.mark.story("U33")
def test_buy_modal_shows_vs_base_at_par(
    club, shop, always_open, stock, rich_character, player, login
):
    # value_cp == 100 and sell_percent == 100 -> unit price equals base value
    body = login(player).get(url(club, shop, stock), **HX).content.decode()
    assert "Vs base</dt><dd>0 gp</dd>" in body
    # No stray template comment text
    assert "{#" not in body
    assert "#}" not in body
    # "vs base" label appears exactly once (in the <dt>)
    assert body.lower().count("vs base") == 1


@pytest.mark.story("U33")
def test_buy_modal_stock_sell_percent_override(
    club, shop, always_open, stock, rich_character, player, login
):
    stock.sell_percent = 50
    stock.save()
    body = login(player).get(url(club, shop, stock), **HX).content.decode()
    assert "Shop sell %" in body
    assert "50%" in body
    # unit price 50 cp vs base 100 cp -> -0.5 gp
    assert "Vs base</dt><dd>-0.5 gp</dd>" in body
    assert "{#" not in body
    assert "#}" not in body
    assert body.lower().count("vs base") == 1


@pytest.mark.story("U33")
def test_buy_modal_uses_shop_default_when_stock_percent_none(
    club, shop, always_open, stock, rich_character, player, login
):
    shop.sell_percent = 60
    shop.save()
    stock.sell_percent = None
    stock.save()
    body = login(player).get(url(club, shop, stock), **HX).content.decode()
    assert "Shop sell %" in body
    assert "60%" in body
    # unit price 60 cp vs base 100 cp -> -0.4 gp
    assert "Vs base</dt><dd>-0.4 gp</dd>" in body
    assert "{#" not in body
    assert "#}" not in body
    assert body.lower().count("vs base") == 1


@pytest.mark.story("U33")
def test_buy_modal_unlimited_stock(
    club, shop, always_open, unlimited_stock, rich_character, player, login
):
    body = login(player).get(url(club, shop, unlimited_stock), **HX).content.decode()
    assert "Base value" in body
    assert "Shop sell %" in body
    assert "Vs base</dt><dd>0 gp</dd>" in body
    assert "{#" not in body
    assert "#}" not in body
    assert body.lower().count("vs base") == 1


@pytest.mark.story("U33")
def test_buy_modal_zero_value_item(club, shop, always_open, rich_character, player, login):
    freebie = Item.objects.create(club=club, name="Freebie", value_cp=0)
    free_stock = ShopStock.objects.create(shop=shop, item=freebie, quantity=2)
    body = login(player).get(url(club, shop, free_stock), **HX).content.decode()
    assert "Base value" in body
    assert "0 cp" in body  # format_coins(0)
    assert "Vs base</dt><dd>0 gp</dd>" in body
    assert "{#" not in body
    assert "#}" not in body
    assert body.lower().count("vs base") == 1


@pytest.mark.story("U33")
def test_buy_modal_htmx_quantity_keeps_price_comparison(
    club, shop, always_open, stock, rich_character, player, login
):
    base = login(player).get(url(club, shop, stock), **HX).content.decode()
    altered = login(player).get(url(club, shop, stock) + "?quantity=2", **HX).content.decode()
    assert "Vs base</dt><dd>0 gp</dd>" in base
    assert "Vs base</dt><dd>0 gp</dd>" in altered
    assert "Base value" in altered
    assert "Shop sell %" in altered
    assert "{#" not in base and "{#" not in altered
    assert "#}" not in base and "#}" not in altered
    assert base.lower().count("vs base") == 1
    assert altered.lower().count("vs base") == 1


@pytest.mark.story("U33")
def test_buy_modal_shows_expected_price_hidden_field(
    club, shop, always_open, stock, rich_character, player, login
):
    body = login(player).get(url(club, shop, stock), **HX).content.decode()
    assert f'name="expected_price" value="{sell_price(stock)}"' in body


@pytest.mark.story("U33")
def test_buy_modal_buys_at_shown_price(
    club, shop, always_open, stock, rich_character, player, login
):
    client = login(player)
    shown = sell_price(stock)
    resp = client.post(url(club, shop, stock), {"quantity": 1, "expected_price": shown}, **HX)
    assert resp.status_code == 204
    assert resp["HX-Redirect"] == reverse("shops:detail", args=[club.slug, shop.pk])
    assert purchases().count() == 1
    stock.refresh_from_db()
    assert stock.quantity == 1


@pytest.mark.story("U33")
def test_buy_modal_rejects_stale_price_and_warns(
    club, shop, always_open, stock, rich_character, player, login
):
    client = login(player)
    shown = sell_price(stock)
    # Change the price before submitting (a stale page / another buyer).
    stock.sell_percent = 50
    stock.save()
    new_price = sell_price(stock)
    resp = client.post(url(club, shop, stock), {"quantity": 1, "expected_price": shown}, **HX)
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "The price changed from 1 gp to 5 sp." in body
    assert purchases().count() == 0
    stock.refresh_from_db()
    assert stock.quantity == 2
    # The hidden field is refreshed to the new price so a second click confirms.
    assert f'name="expected_price" value="{new_price}"' in body

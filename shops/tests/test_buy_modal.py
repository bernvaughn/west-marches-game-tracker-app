import json
import re

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from items.models import Item
from ledger.models import LedgerEntry
from ledger.services import Line, coin_balance, record
from ledger.tests.helpers import coin_plain
from shops.models import ShopStock
from shops.services import sell_price

pytestmark = [pytest.mark.django_db, pytest.mark.story("U33")]
HX = {"HTTP_HX_REQUEST": "true"}


def hx_from(club, shop):
    return {**HX, "HTTP_HX_CURRENT_URL": "http://testserver" + detail_path(club, shop)}


def detail_path(club, shop):
    return reverse("shops:detail", args=[club.slug, shop.pk])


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
    assert "Price details" in body and "You will have" in body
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


@pytest.mark.story("U928")
def test_htmx_confirm_closes_modal_and_refreshes(
    club, shop, always_open, stock, rich_character, player, login
):
    c = login(player)
    resp = c.post(url(club, shop, stock), {"quantity": 1}, **hx_from(club, shop))
    assert resp.status_code == 204
    assert "HX-Redirect" not in resp
    trigger = json.loads(resp["HX-Trigger"])
    assert "shopStockChanged" in trigger
    assert "appModalClose" in trigger
    assert "Bought" in trigger["toast"]["message"]
    assert purchases().count() == 1
    stock.refresh_from_db()
    assert stock.quantity == 1
    assert "Bought" not in c.get(detail_path(club, shop)).content.decode()


@pytest.mark.story("U928")
def test_htmx_buy_without_current_url_redirects_and_flashes(
    club, shop, always_open, stock, rich_character, player, login
):
    c = login(player)
    resp = c.post(url(club, shop, stock), {"quantity": 1}, **HX)
    assert resp["HX-Redirect"] == detail_path(club, shop)
    assert "Bought" in c.get(resp["HX-Redirect"]).content.decode()


@pytest.mark.story("U928")
def test_htmx_buy_from_other_page_redirects(
    club, shop, always_open, stock, rich_character, player, login
):
    resp = login(player).post(
        url(club, shop, stock),
        {"quantity": 1},
        **HX,
        HTTP_HX_CURRENT_URL="http://testserver/c/elsewhere/",
    )
    assert resp["HX-Redirect"] == detail_path(club, shop)


@pytest.mark.story("U928")
def test_htmx_failed_buy_from_shop_page_rerenders_modal(
    club, shop, always_open, stock, character, player, login
):
    resp = login(player).post(url(club, shop, stock), {"quantity": 1}, **hx_from(club, shop))
    assert resp.status_code == 200
    assert "cannot afford" in resp.content.decode()
    assert "HX-Trigger" not in resp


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
    body = coin_plain(login(player).get(url(club, shop, stock), **HX).content.decode())
    assert "Usual value" in body
    assert "1 gp" in body  # item.value_cp == 100 cp


@pytest.mark.story("U33")
def test_buy_modal_shows_shop_sell_percent(
    club, shop, always_open, stock, rich_character, player, login
):
    body = login(player).get(url(club, shop, stock), **HX).content.decode()
    assert "This shop charges" in body
    assert "100%" in body  # shop default sell_percent


@pytest.mark.story("U33")
def test_buy_modal_shows_vs_base_at_par(
    club, shop, always_open, stock, rich_character, player, login
):
    # value_cp == 100 and sell_percent == 100 -> unit price equals base value
    body = login(player).get(url(club, shop, stock), **HX).content.decode()
    assert "Compared with usual value</dt><dd>0 gp</dd>" in body
    # No stray template comment text
    assert "{#" not in body
    assert "#}" not in body
    # "vs base" label appears exactly once (in the <dt>)
    assert body.count("Compared with usual value") == 1


@pytest.mark.story("U33")
def test_buy_modal_stock_sell_percent_override(
    club, shop, always_open, stock, rich_character, player, login
):
    stock.sell_percent = 50
    stock.save()
    body = login(player).get(url(club, shop, stock), **HX).content.decode()
    assert "This shop charges" in body
    assert "50%" in body
    # unit price 50 cp vs base 100 cp -> -0.5 gp
    assert "Compared with usual value</dt><dd>-0.5 gp</dd>" in body
    assert "{#" not in body
    assert "#}" not in body
    assert body.count("Compared with usual value") == 1


@pytest.mark.story("U33")
def test_buy_modal_uses_shop_default_when_stock_percent_none(
    club, shop, always_open, stock, rich_character, player, login
):
    shop.sell_percent = 60
    shop.save()
    stock.sell_percent = None
    stock.save()
    body = login(player).get(url(club, shop, stock), **HX).content.decode()
    assert "This shop charges" in body
    assert "60%" in body
    # unit price 60 cp vs base 100 cp -> -0.4 gp
    assert "Compared with usual value</dt><dd>-0.4 gp</dd>" in body
    assert "{#" not in body
    assert "#}" not in body
    assert body.count("Compared with usual value") == 1


@pytest.mark.story("U33")
def test_buy_modal_unlimited_stock(
    club, shop, always_open, unlimited_stock, rich_character, player, login
):
    body = login(player).get(url(club, shop, unlimited_stock), **HX).content.decode()
    assert "Usual value" in body
    assert "This shop charges" in body
    assert "Compared with usual value</dt><dd>0 gp</dd>" in body
    assert "{#" not in body
    assert "#}" not in body
    assert body.count("Compared with usual value") == 1


@pytest.mark.story("U33")
def test_buy_modal_zero_value_item(club, shop, always_open, rich_character, player, login):
    freebie = Item.objects.create(club=club, name="Freebie", value_cp=0)
    free_stock = ShopStock.objects.create(shop=shop, item=freebie, quantity=2)
    body = coin_plain(login(player).get(url(club, shop, free_stock), **HX).content.decode())
    assert "Usual value" in body
    assert "0 cp" in body  # format_coins(0)
    assert "Compared with usual value</dt><dd>0 gp</dd>" in body
    assert "{#" not in body
    assert "#}" not in body
    assert body.count("Compared with usual value") == 1


@pytest.mark.story("U33")
def test_buy_modal_htmx_quantity_keeps_price_comparison(
    club, shop, always_open, stock, rich_character, player, login
):
    base = login(player).get(url(club, shop, stock), **HX).content.decode()
    altered = login(player).get(url(club, shop, stock) + "?quantity=2", **HX).content.decode()
    assert "Compared with usual value</dt><dd>0 gp</dd>" in base
    assert "Compared with usual value</dt><dd>0 gp</dd>" in altered
    assert "Usual value" in altered
    assert "This shop charges" in altered
    assert "{#" not in base and "{#" not in altered
    assert "#}" not in base and "#}" not in altered
    assert base.count("Compared with usual value") == 1
    assert altered.count("Compared with usual value") == 1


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
    resp = client.post(
        url(club, shop, stock),
        {"quantity": 1, "expected_price": shown},
        **hx_from(club, shop),
    )
    assert resp.status_code == 204
    assert "shopStockChanged" in json.loads(resp["HX-Trigger"])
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


def text(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split()).replace(" .", ".")


def summary(html):
    return text(re.search(r'<div id="buy-summary">(.*?)</div>', html, re.S).group(1))


@pytest.mark.story("U686")
def test_buy_sentence_one_unit(club, shop, always_open, stock, rich_character, player, login):
    body = coin_plain(login(player).get(url(club, shop, stock), **HX).content.decode())
    assert summary(body).startswith("1 Rope for 1 gp. You will have 9 gp left.")


@pytest.mark.story("U686")
def test_buy_sentence_follows_quantity(
    club, shop, always_open, stock, rich_character, player, login
):
    body = coin_plain(
        login(player).get(url(club, shop, stock) + "?quantity=2", **HX).content.decode()
    )
    assert summary(body).startswith("2 × Rope for 2 gp. You will have 8 gp left.")


@pytest.mark.story("U686")
def test_buy_short_shows_need_and_junk(club, shop, always_open, stock, character, player, login):
    from ledger.services import Line, record

    record(character, "award", [Line(coins=50)])
    body = coin_plain(login(player).get(url(club, shop, stock), **HX).content.decode())
    sentence = summary(body)
    assert "1 Rope for 1 gp." in sentence
    assert "You will have" not in sentence
    assert "You need" not in sentence
    assert "You need 5 sp more." in body
    assert "wm-buy-short" in body
    assert "Your junk would sell for" not in body


@pytest.mark.story("U686")
def test_buy_not_short_has_no_junk_line(
    club, shop, always_open, stock, rich_character, player, login
):
    body = login(player).get(url(club, shop, stock), **HX).content.decode()
    assert "Your junk would sell for" not in body
    assert "You need" not in body


@pytest.mark.story("U687")
def test_buy_stepper_markup(club, shop, always_open, stock, rich_character, player, login):
    body = login(player).get(url(club, shop, stock), **HX).content.decode()
    assert "data-wm-stepper" in body
    assert body.count("data-wm-step=") == 2
    assert 'min="1"' in body and 'max="2"' in body
    assert f'hx-get="{url(club, shop, stock)}"' in body
    assert ">Quantity</label>" in body
    assert 'class="wm-modal-sheet"' in body


@pytest.mark.story("U687")
def test_buy_stepper_unlimited_has_no_max(
    club, shop, always_open, unlimited_stock, rich_character, player, login
):
    body = login(player).get(url(club, shop, unlimited_stock), **HX).content.decode()
    assert "data-wm-stepper" in body
    assert 'max="' not in body


@pytest.mark.story("U687")
def test_buy_price_details_closed_with_plain_words(
    club, shop, always_open, stock, rich_character, player, login
):
    body = login(player).get(url(club, shop, stock), **HX).content.decode()
    assert '<details class="wm-price-details">' in body
    for word in ("Price each", "Usual value", "Compared with usual value", "Left in stock"):
        assert word in body
    assert "You have" in body


@pytest.mark.story("U686")
def test_buy_sentence_exact_for_zero_left(club, shop, always_open, character, player, login):
    from ledger.services import Line, record

    potion = Item.objects.create(club=club, name="Healing potion", value_cp=5000)
    potion_stock = ShopStock.objects.create(shop=shop, item=potion, quantity=2)
    record(character, "award", [Line(coins=5000)])
    body = coin_plain(login(player).get(url(club, shop, potion_stock), **HX).content.decode())
    assert text(body).count("1 Healing potion for 50 gp. You will have 0 gp left.") == 1


@pytest.mark.story("U962")
def test_stock_fragment_has_focus_keys_and_heading(
    club, shop, always_open, stock, rich_character, player, login
):
    c = login(player)
    base = reverse("shops:detail", args=[club.slug, shop.pk])
    for suffix in ("?view=table", "?view=shelves"):
        body = c.get(base + suffix, **{"HTTP_HX_REQUEST": "true"}).content.decode()
        assert f'data-wm-focus-key="stock-{stock.pk}"' in body
    table = c.get(base + "?view=table").content.decode()
    assert 'id="shop-stock-heading"' in table


@pytest.mark.story("U962")
def test_stock_fragment_shows_need_hint_after_buy(
    club, shop, always_open, stock, rich_character, player, login
):
    c = login(player)
    price = sell_price(stock)
    balance = coin_balance(rich_character)
    record(rich_character, "adjustment", [Line(coins=-(balance - price))])
    base = detail_path(club, shop)
    assert "wm-shop-need" not in c.get(base + "?view=table").content.decode()
    c.post(url(club, shop, stock), {"quantity": 1}, **hx_from(club, shop))
    body = c.get(base + "?view=table").content.decode()
    assert "wm-shop-need" in body
    assert "Balance:" in body


@pytest.mark.story("U986")
def test_buy_zero_left_marks_the_gold_unit(club, shop, always_open, character, player, login):
    from ledger.services import Line, record

    potion = Item.objects.create(club=club, name="Healing potion", value_cp=5000)
    potion_stock = ShopStock.objects.create(shop=shop, item=potion, quantity=2)
    record(character, "award", [Line(coins=5000)])
    raw = login(player).get(url(club, shop, potion_stock), **HX).content.decode()
    after = raw.split('wm-buy-after">')[1].split("</span> left")[0]
    assert 'class="wm-coin-unit"' in after
    assert 'title="gold pieces"' in after
    assert coin_plain(after) == "0 gp"

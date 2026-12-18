from datetime import date

import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from player_characters.junk import set_junk
from shops.models import Rotation, Shop, ShopBuyEntry, ShopStock
from shops.services import buy_price
from shops.services.junk_selling import build_junk_rows, split_refused
from tests.html_utils import strip_tokens

pytestmark = pytest.mark.django_db


@pytest.fixture
def open_shop(club, shop):
    Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1)).shops.add(shop)
    return shop


@pytest.fixture
def gem(club):
    return Item.objects.create(club=club, name="Gem", value_cp=300)


def card(client, club, shop):
    body = client.get(reverse("shops:detail", args=[club.slug, shop.id])).content.decode()
    return body[body.index('id="your-inventory"') :]


def whitelist(shop, *entries):
    shop.buy_mode = Shop.BuyMode.WHITELIST
    shop.save()
    for item, pct in entries:
        ShopBuyEntry.objects.create(shop=shop, item=item, buy_percent=pct)


@pytest.mark.story("U320")
def test_refused_item_hidden_with_line(login, player, club, open_shop, character, item, gem):
    record(character, "award", [Line(item=item, quantity=1), Line(item=gem, quantity=1)])
    whitelist(open_shop, (item, None))
    c = card(login(player), club, open_shop)
    assert "Rope" in c and "Gem" not in c
    assert "1 item this shop won't buy is hidden." in c
    assert reverse("shops:sell_item", args=[club.slug, open_shop.id, gem.pk]) not in c
    assert reverse("shops:sell_item", args=[club.slug, open_shop.id, item.pk]) in c


@pytest.mark.story("U320")
def test_hidden_line_plural(login, player, club, open_shop, character, item, gem):
    record(character, "award", [Line(item=item, quantity=1), Line(item=gem, quantity=1)])
    whitelist(open_shop)
    c = card(login(player), club, open_shop)
    assert "2 items this shop won't buy are hidden." in c
    assert "No items yet." not in c


@pytest.mark.story("U320")
def test_everything_mode_has_no_hidden_line(login, player, club, open_shop, character, item):
    record(character, "award", [Line(item=item, quantity=1)])
    c = card(login(player), club, open_shop)
    assert "this shop won't buy" not in c and "Rope" in c


@pytest.mark.story("U320")
def test_prices_use_buy_terms(login, player, club, open_shop, character, item):
    from shops.views.browse import _inventory_context

    record(character, "award", [Line(item=item, quantity=1)])
    ShopStock.objects.create(shop=open_shop, item=item, quantity=1, buy_percent=70)
    whitelist(open_shop, (item, 90))
    rows = _inventory_context(character, open_shop)["inventory_rows"]
    assert [r["price"] for r in rows] == [buy_price(open_shop, item)] == [90]


def junk_setup(character, player, item, gem):
    record(character, "award", [Line(item=item, quantity=2), Line(item=gem, quantity=1)])
    set_junk(character, item, 2, player)
    set_junk(character, gem, 1, player)


@pytest.mark.story("U320")
def test_junk_modal_leaves_out_refused(login, player, club, open_shop, character, item, gem):
    junk_setup(character, player, item, gem)
    whitelist(open_shop, (item, None))
    body = strip_tokens(
        login(player).get(reverse("shops:sell_junk", args=[club.slug, open_shop.id]))
    )
    assert "1 junk item this shop won't buy is left out." in body
    assert "Rope" in body and "Gem" not in body


@pytest.mark.story("U320")
def test_all_junk_refused(login, player, club, open_shop, character, item, gem):
    junk_setup(character, player, item, gem)
    whitelist(open_shop)
    client = login(player)
    body = client.get(reverse("shops:sell_junk", args=[club.slug, open_shop.id])).content.decode()
    assert "This shop won't buy any of your junk." in body
    assert "Sell ticked items" not in body
    c = card(client, club, open_shop)
    assert "This shop won't buy any of your junk." in c and "Sell junk</a>" not in c


@pytest.mark.story("U320")
def test_split_refused(club, open_shop, character, player, item, gem):
    junk_setup(character, player, item, gem)
    whitelist(open_shop, (gem, None))
    offered, refused = split_refused(build_junk_rows(character, open_shop))
    assert [r["item"] for r in offered] == [gem]
    assert [r["item"] for r in refused] == [item]

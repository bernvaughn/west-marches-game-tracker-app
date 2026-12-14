from datetime import date

import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from player_characters.junk import set_junk
from shops.models import Rotation, Shop, ShopBuyEntry

pytestmark = pytest.mark.django_db


@pytest.fixture
def rotation(club):
    return Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))


@pytest.fixture
def junk(club, player, character, item):
    torch = Item.objects.create(club=club, name="Torch", value_cp=50)
    record(character, "award", [Line(item=item, quantity=1), Line(item=torch, quantity=1)])
    set_junk(character, item, 1, player)
    set_junk(character, torch, 1, player)
    return item, torch


def shop_with(club, rotation, name, pct, *only):
    shop = Shop.objects.create(club=club, name=name, buy_percent=pct)
    rotation.shops.add(shop)
    if only is not None and only != ("all",):
        shop.buy_mode = Shop.BuyMode.WHITELIST
        shop.save()
        for i in only:
            ShopBuyEntry.objects.create(shop=shop, item=i)
    return shop


def modal(login, player, club):
    url = reverse("accounts:quick_action_sell_junk", args=[club.slug])
    return login(player).get(url).content.decode()


@pytest.mark.story("U320")
def test_skips_better_shop_that_refuses_all(login, player, club, rotation, junk):
    shop_with(club, rotation, "Pricey", 90)
    shop_with(club, rotation, "Everything", 50, "all")
    body = modal(login, player, club)
    assert "to Everything." in body and body.count('name="item"') == 2


@pytest.mark.story("U320")
def test_left_out_count(login, player, club, rotation, junk):
    rope, _ = junk
    shop_with(club, rotation, "Ropes", 50, rope)
    body = modal(login, player, club)
    assert "1 junk item this shop won't buy is left out." in body
    assert body.count('name="item"') == 1


@pytest.mark.story("U320")
def test_no_buyer(login, player, club, rotation, junk):
    shop_with(club, rotation, "Nothing", 50)
    body = modal(login, player, club)
    assert "No open shop buys any of your junk." in body
    assert "Sell ticked items" not in body

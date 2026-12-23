from datetime import date

import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from player_characters.junk import set_junk
from shops.models import Rotation, Shop, ShopBuyEntry

pytestmark = pytest.mark.django_db


def make_shop(club, rotation, name, street, *entries):
    shop = Shop.objects.create(club=club, name=name, street_position=street)
    rotation.shops.add(shop)
    if entries is not None and entries != ("all",):
        shop.buy_mode = Shop.BuyMode.WHITELIST
        shop.save()
        for e in entries:
            ShopBuyEntry.objects.create(shop=shop, item=e)
    return shop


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


def pick(login, player, club):
    return login(player).get(reverse("shops:sell_junk_pick", args=[club.slug]))


@pytest.mark.story("U320")
def test_lists_only_buyers_with_refused_names(login, player, club, rotation, junk):
    rope, _ = junk
    make_shop(club, rotation, "Alpha", 1, "all")
    make_shop(club, rotation, "Bravo", 2, rope)
    make_shop(club, rotation, "Charlie", 3)
    body = pick(login, player, club).content.decode()
    assert "Alpha" in body and "Bravo" in body and "Charlie" not in body
    assert "Won't buy: Torch" in body
    assert "1 open shop won't buy any of your junk." in body


@pytest.mark.story("U320")
def test_one_buyer_opens_that_shop(login, player, club, rotation, junk):
    rope, _ = junk
    make_shop(club, rotation, "Alpha", 1)
    bravo = make_shop(club, rotation, "Bravo", 2, rope)
    resp = login(player).get(
        reverse("shops:sell_junk_pick", args=[club.slug]), HTTP_HX_REQUEST="true"
    )
    assert resp.status_code == 200
    assert f'hx-post="{reverse("shops:sell_junk", args=[club.slug, bravo.pk])}"' in (
        resp.content.decode()
    )
    plain = login(player).get(reverse("shops:sell_junk_pick", args=[club.slug]))
    assert plain.status_code == 302
    assert plain["Location"] == reverse("shops:sell_junk", args=[club.slug, bravo.pk])


@pytest.mark.story("U320")
def test_no_buyer_says_so(login, player, club, rotation, junk):
    make_shop(club, rotation, "Alpha", 1)
    make_shop(club, rotation, "Bravo", 2)
    body = pick(login, player, club).content.decode()
    assert "No open shop buys any of your junk." in body
    assert "sell-junk/" not in body

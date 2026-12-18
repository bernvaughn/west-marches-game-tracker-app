from datetime import date

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from accounts.models import Membership
from ledger.services import Line, record
from player_characters.models import Character, SelectedCharacter
from shops.models import Rotation, Shop, ShopStock
from wishlist.models import WishlistEntry

pytestmark = [pytest.mark.django_db, pytest.mark.story("U583")]


@pytest.fixture
def setup(club, character, item):
    shop = Shop.objects.create(club=club, name="Lantern", keeper_name="M", sell_percent=100)
    rot = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    rot.shops.add(shop)
    stock = ShopStock.objects.create(shop=shop, item=item, quantity=5)
    record(character, "award", [Line(coins=1000)])
    SelectedCharacter.objects.update_or_create(
        membership=character.owner, defaults={"character": character}
    )
    return shop, stock


def _buy(login, club, player, character, shop, stock):
    c = login(player)
    resp = c.post(
        reverse("shops:buy", args=[club.slug, shop.pk, stock.pk]),
        {"character": character.pk, "quantity": 1},
    )
    assert resp.status_code == 302
    return [str(m) for m in get_messages(resp.wsgi_request)]


def test_buying_wished_item_clears_wish(login, club, player, character, item, setup):
    shop, stock = setup
    WishlistEntry.objects.create(character=character, item=item)
    msgs = _buy(login, club, player, character, shop, stock)
    assert not WishlistEntry.objects.filter(character=character, item=item).exists()
    assert any("wishlist" in m for m in msgs)


def test_other_characters_wish_stays(login, club, player, character, item, setup, other_player):
    shop, stock = setup
    owner = Membership.objects.get(user=other_player, club=club)
    other = Character.objects.create(club=club, owner=owner, name="Borin")
    WishlistEntry.objects.create(character=other, item=item)
    _buy(login, club, player, character, shop, stock)
    assert WishlistEntry.objects.filter(character=other, item=item).exists()


def test_unwished_buy_has_plain_message(login, club, player, character, setup):
    shop, stock = setup
    msgs = _buy(login, club, player, character, shop, stock)
    assert msgs and not any("wishlist" in m for m in msgs)

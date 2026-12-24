from datetime import date

import pytest
from django.urls import reverse

from items.availability import _stall_quantities, where_to_buy
from items.models import Item
from ledger.models import LedgerEntry
from ledger.services import Line, record
from player_characters import player_shop
from player_characters.models import JunkMark

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1135")]


@pytest.fixture
def seller(character, item):
    record(character, "award", [Line(item=item, quantity=1)])
    JunkMark.objects.create(character=character, item=item, quantity=1)
    character.shop_open = True
    character.save()
    return character


@pytest.fixture
def buyer(other_character):
    record(other_character, "award", [Line(coins=1000)])
    return other_character


def test_zero_value_item_is_not_listed(club, seller, item):
    item.value_cp = 0
    item.save()
    assert player_shop.listed_rows(seller) == []
    assert _stall_quantities(club)[0] == {}
    assert where_to_buy(club, item, date.today(), None).stalls == []


def test_container_with_coin_range_is_not_listed(club, seller, item):
    item.is_container = True
    item.coins_min_cp = 10
    item.coins_max_cp = 100
    item.value_cp = 100
    item.save()
    assert player_shop.listed_rows(seller) == []
    assert _stall_quantities(club)[0] == {}


def test_plain_item_still_listed(club, seller, item):
    assert len(player_shop.listed_rows(seller)) == 1
    assert _stall_quantities(club)[0]


def test_buying_zero_value_item_answers_200_and_records_nothing(client, club, seller, buyer, item):
    other = Item.objects.create(club=club, name="Lamp", value_cp=50)
    record(seller, "award", [Line(item=other, quantity=1)])
    JunkMark.objects.create(character=seller, item=other, quantity=1)
    item.value_cp = 0
    item.save()
    before = LedgerEntry.objects.count()
    client.force_login(buyer.owner.user)
    url = reverse("shops:player_shop_buy", args=[club.slug, seller.pk, item.pk])
    resp = client.post(url, {"quantity": 1})
    assert resp.status_code == 200
    assert "no value" in resp.content.decode()
    assert LedgerEntry.objects.count() == before


def test_buy_from_refuses_zero_value(seller, buyer, item):
    item.value_cp = 0
    item.save()
    with pytest.raises(player_shop.PlayerShopError, match="no value"):
        player_shop.buy_from(buyer, seller, item, 1)


def test_sheet_menu_shows_reason(client, club, seller, item):
    item.value_cp = 0
    item.save()
    client.force_login(seller.owner.user)
    resp = client.get(reverse("characters:detail", args=[club.slug, seller.pk]) + "?tab=inventory")
    assert "This item has no value, so it cannot be sold." in resp.content.decode()

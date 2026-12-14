import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from items.models import Item
from ledger.models import LedgerEntry
from ledger.services import Line, available_coins, record
from player_characters.junk import set_junk
from shops.buy_rules import buy_percent_for, shop_buys
from shops.models import Shop, ShopBuyEntry, ShopStock
from shops.selling import NotBought, SellLineError, sale_total, sell, sell_many

pytestmark = [pytest.mark.story("U318"), pytest.mark.django_db]


@pytest.fixture
def loot(character, item):
    record(character, "award", [Line(item=item, quantity=5)])
    return item


@pytest.fixture
def torch(club):
    return Item.objects.create(club=club, name="Torch", value_cp=10)


def _mode(shop, mode):
    shop.buy_mode = mode
    shop.save()


def test_default_mode_prices_as_before(shop, item):
    assert shop.buy_mode == Shop.BuyMode.EVERYTHING
    assert buy_percent_for(shop, item) == 50
    ShopStock.objects.create(shop=shop, item=item, buy_percent=70)
    assert buy_percent_for(shop, item) == 70
    ShopBuyEntry.objects.create(shop=shop, item=item, buy_percent=90)
    assert buy_percent_for(shop, item) == 70


def test_whitelist_prices_entry_then_stock_then_default(shop, item, torch):
    _mode(shop, Shop.BuyMode.WHITELIST)
    ShopBuyEntry.objects.create(shop=shop, item=item, buy_percent=90)
    ShopStock.objects.create(shop=shop, item=item, buy_percent=70)
    assert buy_percent_for(shop, item) == 90
    ShopBuyEntry.objects.create(shop=shop, item=torch)
    assert buy_percent_for(shop, torch) == 50
    ShopStock.objects.create(shop=shop, item=torch, buy_percent=65)
    assert buy_percent_for(shop, torch) == 65


def test_whitelist_refuses_stocked_unlisted_and_empty_list(shop, item):
    _mode(shop, Shop.BuyMode.WHITELIST)
    assert not shop_buys(shop, item)
    ShopStock.objects.create(shop=shop, item=item)
    assert not shop_buys(shop, item)
    assert sale_total(shop, item, 1) == 0


def test_stocked_only(shop, item, torch):
    _mode(shop, Shop.BuyMode.STOCKED)
    ShopStock.objects.create(shop=shop, item=item, quantity=0, buy_percent=80)
    assert buy_percent_for(shop, item) == 80
    assert not shop_buys(shop, torch)
    ShopBuyEntry.objects.create(shop=shop, item=torch, buy_percent=99)
    assert not shop_buys(shop, torch)


def test_changing_mode_keeps_entries_and_overrides(shop, item):
    entry = ShopBuyEntry.objects.create(shop=shop, item=item, buy_percent=90)
    line = ShopStock.objects.create(shop=shop, item=item, buy_percent=70)
    for mode in Shop.BuyMode.values:
        _mode(shop, mode)
    entry.refresh_from_db()
    line.refresh_from_db()
    assert (entry.buy_percent, line.buy_percent) == (90, 70)


def test_whitelist_sells_without_stock(character, shop, always_open, loot):
    _mode(shop, Shop.BuyMode.WHITELIST)
    ShopBuyEntry.objects.create(shop=shop, item=loot, buy_percent=80)
    sell(character, shop, loot, 1)
    assert available_coins(character) == 80


def test_sell_refused(character, shop, always_open, loot):
    _mode(shop, Shop.BuyMode.WHITELIST)
    with pytest.raises(NotBought, match="Lantern does not buy Rope"):
        sell(character, shop, loot, 1)
    assert not LedgerEntry.objects.filter(kind="sale").exists()


def test_sell_many_refusal_rolls_back(character, shop, always_open, loot, torch, player):
    record(character, "award", [Line(item=torch, quantity=1)])
    set_junk(character, loot, 1, player)
    set_junk(character, torch, 1, player)
    _mode(shop, Shop.BuyMode.WHITELIST)
    ShopBuyEntry.objects.create(shop=shop, item=loot)
    with pytest.raises(SellLineError, match="does not buy Torch"):
        sell_many(character, shop, [(loot, 1), (torch, 1)], actor=player)
    assert not LedgerEntry.objects.filter(kind="sale").exists()


def test_sell_modal_get_shows_error(club, player, login, character, shop, always_open, loot):
    _mode(shop, Shop.BuyMode.STOCKED)
    url = reverse("shops:sell_item", args=[club.slug, shop.id, loot.id])
    r = login(player).get(url, {"quantity": 1}, HTTP_HX_REQUEST="true")
    assert "Lantern does not buy Rope" in r.content.decode()


def test_sell_item_post_refused(club, player, login, character, shop, always_open, loot):
    _mode(shop, Shop.BuyMode.WHITELIST)
    url = reverse("shops:sell_item", args=[club.slug, shop.id, loot.id])
    r = login(player).post(url, {"quantity": 1, "confirmed": "1"}, follow=True)
    assert "Lantern does not buy Rope" in r.content.decode()
    assert not LedgerEntry.objects.filter(kind="sale").exists()


def test_sell_junk_posts_refused(club, player, login, character, shop, always_open, loot):
    set_junk(character, loot, 2, player)
    _mode(shop, Shop.BuyMode.WHITELIST)
    client = login(player)
    shop_url = reverse("shops:sell_junk", args=[club.slug, shop.pk])
    quick_url = reverse("accounts:quick_action_sell_junk", args=[club.slug])
    for url in (shop_url, quick_url):
        r = client.post(url, {"item": [loot.pk], f"qty_{loot.pk}": 2})
        assert "Lantern does not buy Rope" in r.content.decode()
    assert not LedgerEntry.objects.filter(kind="sale").exists()


def test_buy_entry_refuses_other_club_item(shop, other_club):
    foreign = Item.objects.create(club=other_club, name="Foreign", value_cp=5)
    with pytest.raises(ValidationError):
        ShopBuyEntry(shop=shop, item=foreign).full_clean()

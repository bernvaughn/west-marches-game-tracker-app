import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from accounts.models import Club
from items.models import Item, ItemTag
from ledger.services import Line, record
from shops.buy_rules import buy_percent_for, shop_buys
from shops.models import Shop, ShopBuyEntry, ShopBuyTagEntry, ShopStock
from shops.selling import NotBought, sell

pytestmark = [pytest.mark.story("U319"), pytest.mark.django_db]


@pytest.fixture(autouse=True)
def whitelist(shop):
    shop.buy_mode = Shop.BuyMode.WHITELIST
    shop.save()


@pytest.fixture
def gem_tag(club):
    return ItemTag.objects.create(club=club, name="Gem")


@pytest.fixture
def ruby(club, gem_tag):
    ruby = Item.objects.create(club=club, name="Ruby", value_cp=100)
    ruby.tags.add(gem_tag)
    return ruby


def test_tagged_item_bought_at_default_untagged_refused(shop, item, ruby, gem_tag):
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem_tag)
    assert buy_percent_for(shop, ruby) == shop.buy_percent
    assert not shop_buys(shop, item)


def test_item_tagged_later_is_bought(shop, item, gem_tag):
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem_tag)
    assert not shop_buys(shop, item)
    item.tags.add(gem_tag)
    assert shop_buys(shop, item)


def test_traits_text_never_matches(shop, club, gem_tag):
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem_tag)
    opal = Item.objects.create(club=club, name="Opal", value_cp=50, traits="Gem")
    assert not shop_buys(shop, opal)


def test_retired_tag_keeps_entry_and_matches_nothing(shop, ruby, gem_tag):
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem_tag, buy_percent=80)
    gem_tag.retired = True
    gem_tag.save()
    assert ShopBuyTagEntry.objects.filter(shop=shop).count() == 1
    assert not shop_buys(shop, ruby)
    gem_tag.retired = False
    gem_tag.save()
    assert buy_percent_for(shop, ruby) == 80


def test_item_entry_percent_beats_tag(shop, ruby, gem_tag):
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem_tag, buy_percent=80)
    ShopBuyEntry.objects.create(shop=shop, item=ruby, buy_percent=95)
    assert buy_percent_for(shop, ruby) == 95


def test_item_entry_without_percent_uses_tag_percent(shop, ruby, gem_tag):
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem_tag, buy_percent=80)
    ShopBuyEntry.objects.create(shop=shop, item=ruby)
    assert buy_percent_for(shop, ruby) == 80


def test_tag_percent_beats_stock_override(shop, ruby, gem_tag):
    ShopStock.objects.create(shop=shop, item=ruby, buy_percent=70)
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem_tag, buy_percent=80)
    assert buy_percent_for(shop, ruby) == 80


def test_highest_of_several_tags_wins(shop, club, ruby, gem_tag):
    other = ItemTag.objects.create(club=club, name="Shiny")
    ruby.tags.add(other)
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem_tag, buy_percent=60)
    ShopBuyTagEntry.objects.create(shop=shop, tag=other, buy_percent=90)
    assert buy_percent_for(shop, ruby) == 90


def test_tag_entry_without_percent_falls_to_stock_then_default(shop, ruby, gem_tag):
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem_tag)
    assert buy_percent_for(shop, ruby) == shop.buy_percent
    ShopStock.objects.create(shop=shop, item=ruby, buy_percent=65)
    assert buy_percent_for(shop, ruby) == 65


@pytest.mark.parametrize("mode", [Shop.BuyMode.EVERYTHING, Shop.BuyMode.STOCKED])
def test_other_modes_ignore_tag_entries(shop, ruby, gem_tag, mode):
    shop.buy_mode = mode
    shop.save()
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem_tag, buy_percent=99)
    if mode == Shop.BuyMode.EVERYTHING:
        assert buy_percent_for(shop, ruby) == shop.buy_percent
    else:
        assert not shop_buys(shop, ruby)


def test_sell_accepts_tagged_item_and_refuses_other(
    shop, always_open, character, item, ruby, gem_tag
):
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem_tag, buy_percent=80)
    record(character, "award", [Line(item=ruby, quantity=1), Line(item=item, quantity=1)])
    entry = sell(character, shop, ruby, 1)
    assert entry is not None
    with pytest.raises(NotBought):
        sell(character, shop, item, 1)


def test_clean_refuses_tag_of_another_club(shop, gem_tag):
    other_club = Club.objects.create(name="Other")
    foreign = ItemTag.objects.create(club=other_club, name="Gem")
    with pytest.raises(ValidationError):
        ShopBuyTagEntry(shop=shop, tag=foreign).clean()
    ShopBuyTagEntry(shop=shop, tag=gem_tag).clean()


def test_tag_unique_per_shop(shop, gem_tag):
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem_tag)
    with pytest.raises(IntegrityError), transaction.atomic():
        ShopBuyTagEntry.objects.create(shop=shop, tag=gem_tag)

from datetime import date

import pytest
from django.urls import reverse

from accounts.models import Membership
from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item
from ledger.services import Line, record
from player_characters.models import Character
from shops.models import Rotation, Shop, ShopDepartment, ShopEnchantment, ShopStock


def make_departments(shop, *tags):
    """Create department rows for ``shop`` at positions 1..n for the given tags."""
    return ShopDepartment.objects.bulk_create(
        ShopDepartment(shop=shop, tag=tag, position=position)
        for position, tag in enumerate(tags, start=1)
    )


@pytest.fixture
def shop(club):
    return Shop.objects.create(
        club=club, name="Lantern", keeper_name="Marta", sell_percent=100, buy_percent=50
    )


@pytest.fixture
def torch(club):
    return Item.objects.create(club=club, name="Torch", value_cp=10)


@pytest.fixture
def other_shop(other_club):
    return Shop.objects.create(club=other_club, name="Elsewhere")


@pytest.fixture
def always_open(club, shop):
    rotation = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    rotation.shops.add(shop)
    return rotation


@pytest.fixture
def stock(shop, item):
    return ShopStock.objects.create(shop=shop, item=item, quantity=2)


@pytest.fixture
def unlimited_stock(club, shop):
    torch = Item.objects.create(club=club, name="Torch", value_cp=10)
    return ShopStock.objects.create(shop=shop, item=torch, quantity=None)


@pytest.fixture
def rich_character(character):
    record(character, "award", [Line(coins=1000)])
    return character


@pytest.fixture
def other_character(club, other_player):
    owner = Membership.objects.get(user=other_player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Borin")


@pytest.fixture
def closed_shop(club):
    return Shop.objects.create(club=club, name="Shuttered")


@pytest.fixture
def departments(shop):
    """Callable: ``departments(*tags)`` sets the shop's departments at positions 1..n."""

    def _make(*tags):
        return make_departments(shop, *tags)

    return _make


@pytest.fixture
def sell_junk_url():
    """Reverse the shops:sell_junk URL for a given club slug and shop pk."""

    def _reverse(club_slug: str, shop_pk: int):
        return reverse("shops:sell_junk", args=[club_slug, shop_pk])

    return _reverse


@pytest.fixture
def plus_one(club):
    return make_enchantment(club, name_pattern="{base} +1", flat_cp=1000)


@pytest.fixture
def longsword(club):
    return Item.objects.create(club=club, name="Longsword", value_cp=1500)


@pytest.fixture
def plus_one_longsword(longsword, plus_one):
    return make_generated_item(longsword, plus_one)


@pytest.fixture
def enchantment_line(shop, plus_one):
    return ShopEnchantment.objects.create(shop=shop, enchantment=plus_one, quantity=2)

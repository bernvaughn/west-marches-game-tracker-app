import pytest
from django.core.management import call_command

from accounts.models import Club
from shops.models import ShopStock
from wishlist import demo
from wishlist.models import WishlistEntry

pytestmark = [pytest.mark.story("U639"), pytest.mark.django_db]


def test_wishes_are_seeded_once():
    call_command("seed_demo")
    wishes = WishlistEntry.objects.select_related("character", "item")
    assert {w.character.name for w in wishes} == {"Aria Windrunner"}
    assert wishes.count() == 2
    assert ShopStock.objects.filter(item__name="Moonstone amulet").exists()
    demo.seed(Club.objects.get(slug="demo"))
    assert WishlistEntry.objects.count() == 2

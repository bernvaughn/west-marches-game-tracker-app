import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse

from items.models import Item
from items.tests.factories import make_enchantment
from ledger.models import LedgerEntry
from ledger.services import Line, record
from player_characters.models import ItemNote, JunkMark
from shops.enchant_lines import (
    carry_over,
    enchant_price,
    live_lines,
    offers_enchanting,
    removal_credit,
)
from shops.models import ShopEnchantment


def make_line(shop, flat_cp, **kw):
    enchantment = make_enchantment(shop.club, name_pattern=f"{{base}} x{flat_cp}", flat_cp=flat_cp)
    return ShopEnchantment.objects.create(shop=shop, enchantment=enchantment, **kw)


def generated(club, flat_cp, stacked=False):
    from items.tests.factories import make_generated_item

    base = Item.objects.create(club=club, name=f"Base{flat_cp}", value_cp=100)
    return make_generated_item(
        base, make_enchantment(club, flat_cp=flat_cp, name_pattern="{base} E")
    )


@pytest.mark.django_db
@pytest.mark.story("U218")
class TestLines:
    def test_unique(self, shop, enchantment_line, plus_one):
        with pytest.raises(IntegrityError), transaction.atomic():
            ShopEnchantment.objects.create(shop=shop, enchantment=plus_one)

    def test_scoping(self, enchantment_line, other_club):
        assert not ShopEnchantment.objects.for_club(other_club).exists()

    def test_live_lines_order_and_filters(self, shop, other_shop, plus_one):
        b = ShopEnchantment.objects.create(shop=shop, enchantment=plus_one)
        a = ShopEnchantment.objects.create(
            shop=shop, enchantment=make_enchantment(shop.club, name_pattern="a {base}")
        )
        retired = make_enchantment(shop.club, name_pattern="Z {base}", retired=True)
        ShopEnchantment.objects.create(shop=shop, enchantment=retired)
        other = make_enchantment(other_shop.club, name_pattern="O {base}")
        ShopEnchantment.objects.create(shop=other_shop, enchantment=other)
        assert list(live_lines(shop)) == [a, b]

    def test_offers_enchanting(self, shop, plus_one):
        assert not offers_enchanting(shop)
        line = ShopEnchantment.objects.create(shop=shop, enchantment=plus_one, quantity=0)
        assert offers_enchanting(shop)
        plus_one.retired = True
        plus_one.save()
        assert not offers_enchanting(shop)
        assert line.pk


@pytest.mark.django_db
@pytest.mark.story("U219")
class TestPrice:
    def test_shop_default_and_override(self, shop, enchantment_line):
        assert enchant_price(enchantment_line) == 1000
        enchantment_line.sell_percent = 150
        assert enchant_price(enchantment_line) == 1500

    def test_rounds_up(self, shop):
        assert enchant_price(make_line(shop, 5, sell_percent=33)) == 2

    def test_stacked_rounds_once(self, shop):
        assert enchant_price(make_line(shop, 3, sell_percent=50), units=7) == 11

    def test_zero(self, shop):
        assert enchant_price(make_line(shop, 0)) == 0


@pytest.mark.django_db
@pytest.mark.story("U223")
class TestCredit:
    def test_shop_default(self, shop, plus_one_longsword):
        assert removal_credit(shop, plus_one_longsword) == 500

    def test_line_override(self, shop, enchantment_line, plus_one_longsword):
        enchantment_line.buy_percent = 80
        enchantment_line.save()
        assert removal_credit(shop, plus_one_longsword) == 800

    def test_rounds_down(self, shop):
        item = generated(shop.club, 5)
        make_line_for = ShopEnchantment.objects.create(
            shop=shop, enchantment=item.enchantment, buy_percent=33
        )
        assert make_line_for.pk
        assert removal_credit(shop, item) == 1

    def test_stacked_once(self, shop):
        item = generated(shop.club, 3)
        shop.buy_percent = 50
        assert removal_credit(shop, item, units=7) == 10

    def test_plain_item_raises(self, shop, longsword):
        with pytest.raises(ValueError):
            removal_credit(shop, longsword)


@pytest.mark.django_db
@pytest.mark.story("U222")
class TestCarryOver:
    def test_junk_cut(self, character, longsword, plus_one_longsword):
        record(character, "award", [Line(item=longsword, quantity=2)])
        JunkMark.objects.create(character=character, item=longsword, quantity=5)
        carry_over(character, longsword, plus_one_longsword)
        assert JunkMark.objects.get(character=character, item=longsword).quantity == 2

    def test_junk_deleted_at_zero(self, character, longsword, plus_one_longsword):
        JunkMark.objects.create(character=character, item=longsword, quantity=1)
        carry_over(character, longsword, plus_one_longsword)
        assert not JunkMark.objects.filter(character=character).exists()

    def test_junk_within_owned_kept(self, character, longsword, plus_one_longsword):
        record(character, "award", [Line(item=longsword, quantity=3)])
        JunkMark.objects.create(character=character, item=longsword, quantity=2)
        carry_over(character, longsword, plus_one_longsword)
        assert JunkMark.objects.get(character=character, item=longsword).quantity == 2

    def test_note_copied_and_source_kept(self, character, longsword, plus_one_longsword):
        ItemNote.objects.create(character=character, item=longsword, text="mine")
        carry_over(character, longsword, plus_one_longsword)
        assert ItemNote.objects.get(character=character, item=plus_one_longsword).text == "mine"
        assert ItemNote.objects.filter(character=character, item=longsword).exists()

    def test_target_note_kept(self, character, longsword, plus_one_longsword):
        ItemNote.objects.create(character=character, item=longsword, text="old")
        ItemNote.objects.create(character=character, item=plus_one_longsword, text="new")
        carry_over(character, longsword, plus_one_longsword)
        assert ItemNote.objects.get(character=character, item=plus_one_longsword).text == "new"


@pytest.mark.story("U224")
def test_ledger_kinds():
    assert LedgerEntry.Kind.ENCHANTED.label == "Enchanted"
    assert LedgerEntry.Kind.DISENCHANTED.value == "disenchanted"
    assert LedgerEntry.Kind.DISENCHANTED.label == "Enchantment removed"


@pytest.mark.django_db
@pytest.mark.story("U218")
class TestStubs:
    def test_member_gets_404(self, login, player, club, shop, enchantment_line):
        client = login(player)
        url = reverse("shops:enchant", args=[club.slug, shop.pk, enchantment_line.pk])
        assert client.get(url).status_code == 404
        url = reverse("shops:remove_enchantment", args=[club.slug, shop.pk, 1])
        assert client.get(url).status_code == 404

    def test_anonymous_redirects(self, client, club, shop, enchantment_line):
        url = reverse("shops:enchant", args=[club.slug, shop.pk, enchantment_line.pk])
        assert client.get(url).status_code == 302

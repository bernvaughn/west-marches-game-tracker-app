"""Enchant an owned item at a shop: service and picker (U221, U222, U224)."""

from datetime import date

import pytest
from django.utils import timezone

from accounts.features import set_feature
from items.enchanting import ChoiceRequired, NameClash, NotEligible
from items.models import Item
from items.tests.factories import make_enchantment
from ledger.models import LedgerEntry
from ledger.services import InsufficientFunds, Line, available_coins, item_quantities, record
from player_characters.life import InventoryLocked, LifeError, inventory_lock_reason
from player_characters.models import ItemNote, JunkMark
from shops.enchant import enchant, enchantable_rows
from shops.models import ShopEnchantment
from shops.selling import ShopsOff
from shops.services import AlreadySold, NotStocked, PriceChanged, ShopClosed, ShopError

pytestmark = pytest.mark.django_db


def own(character, item, quantity=1):
    record(character, "award", [Line(item=item, quantity=quantity)])


@pytest.fixture
def owner(rich_character, longsword):
    own(rich_character, longsword)
    return rich_character


@pytest.fixture
def ready(always_open, owner):
    return owner


@pytest.mark.story("U221")
def test_enchant_swaps_item_charges_price_and_lowers_line(
    ready, enchantment_line, longsword, player
):
    entry = enchant(ready, enchantment_line, longsword, actor=player)
    qty = item_quantities(ready)
    assert qty.get(longsword.pk, 0) == 0
    assert qty[Item.objects.get(name="Longsword +1").pk] == 1
    assert available_coins(ready) == 0
    enchantment_line.refresh_from_db()
    assert enchantment_line.quantity == 1
    assert entry.kind == "enchanted"
    assert entry.shop == enchantment_line.shop
    assert LedgerEntry.objects.filter(kind="enchanted").count() == 1
    assert entry.lines.count() == 3


@pytest.mark.story("U221")
def test_unlimited_line_stays_unlimited(ready, enchantment_line, longsword):
    enchantment_line.quantity = None
    enchantment_line.save()
    enchant(ready, enchantment_line, longsword)
    enchantment_line.refresh_from_db()
    assert enchantment_line.quantity is None


@pytest.mark.story("U221")
def test_free_enchantment_has_no_coin_line(ready, shop, longsword, club):
    free = make_enchantment(club, name_pattern="{base} of Ease", flat_cp=0)
    line = ShopEnchantment.objects.create(shop=shop, enchantment=free, quantity=1)
    entry = enchant(ready, line, longsword)
    assert entry.lines.count() == 2
    assert available_coins(ready) == 1000


@pytest.mark.story("U222")
def test_stacked_units_price_and_junk_cut(ready, enchantment_line, club):
    arrows = Item.objects.create(
        club=club, name="Arrow", value_cp=1, is_stacked=True, unit_name="arrow"
    )
    own(ready, arrows, 20)
    record(ready, "award", [Line(coins=20000)])
    JunkMark.objects.create(character=ready, item=arrows, quantity=5)
    ItemNote.objects.create(character=ready, item=arrows, text="fletched")
    enchant(ready, enchantment_line, arrows, units=18)
    mark = JunkMark.objects.get(character=ready, item=arrows)
    assert mark.quantity == 2
    generated = Item.objects.get(base_item=arrows)
    assert item_quantities(ready)[generated.pk] == 18
    assert ItemNote.objects.get(character=ready, item=generated).text == "fletched"
    price = -(-(1000 * 18 * enchantment_line.shop.sell_percent) // 100)
    entry = LedgerEntry.objects.get(kind="enchanted")
    assert sum(line.coins for line in entry.lines.all()) == -price


@pytest.mark.story("U222")
def test_plain_item_with_two_units_refused(ready, enchantment_line, longsword):
    with pytest.raises(ShopError):
        enchant(ready, enchantment_line, longsword, units=2)


@pytest.mark.story("U221")
def test_last_line_goes_once(ready, shop, plus_one, longsword, other_character):
    line = ShopEnchantment.objects.create(shop=shop, enchantment=plus_one, quantity=1)
    record(other_character, "award", [Line(coins=1000), Line(item=longsword, quantity=1)])
    enchant(ready, line, longsword)
    with pytest.raises(AlreadySold):
        enchant(other_character, line, longsword)
    assert item_quantities(other_character)[longsword.pk] == 1
    assert available_coins(other_character) == 1000


@pytest.mark.story("U221")
def test_sold_out_line_refused(ready, enchantment_line, longsword):
    ShopEnchantment.objects.filter(pk=enchantment_line.pk).update(quantity=0)
    with pytest.raises(AlreadySold):
        enchant(ready, enchantment_line, longsword)
    assert item_quantities(ready)[longsword.pk] == 1


@pytest.mark.story("U221")
def test_insufficient_funds_rolls_back(always_open, character, enchantment_line, longsword):
    own(character, longsword)
    with pytest.raises(InsufficientFunds):
        enchant(character, enchantment_line, longsword)
    enchantment_line.refresh_from_db()
    assert enchantment_line.quantity == 2
    assert not LedgerEntry.objects.filter(kind="enchanted").exists()


@pytest.mark.story("U221")
def test_stale_price_refused(ready, enchantment_line, longsword):
    with pytest.raises(PriceChanged):
        enchant(ready, enchantment_line, longsword, expected_price=1)
    enchantment_line.refresh_from_db()
    assert enchantment_line.quantity == 2


@pytest.mark.story("U221")
def test_not_eligible_rolls_back(ready, enchantment_line, club):
    magic = Item.objects.create(club=club, name="Wand", value_cp=5, rarity="rare")
    own(ready, magic)
    with pytest.raises(NotEligible):
        enchant(ready, enchantment_line, magic)
    enchantment_line.refresh_from_db()
    assert enchantment_line.quantity == 2


@pytest.mark.story("U221")
def test_choice_required_rolls_back(ready, shop, longsword, club):
    e = make_enchantment(
        club,
        name_pattern="{base} of Warding",
        flat_cp=10,
        choices=["Fire", "Cold"],
        choice_label="Type",
    )
    line = ShopEnchantment.objects.create(shop=shop, enchantment=e, quantity=1)
    with pytest.raises(ChoiceRequired):
        enchant(ready, line, longsword)
    line.refresh_from_db()
    assert line.quantity == 1
    enchant(ready, line, longsword, choice="Fire")
    assert Item.objects.filter(name="Longsword of Warding (Fire)").exists()


@pytest.mark.story("U221")
def test_name_clash_rolls_back(ready, enchantment_line, longsword, club):
    Item.objects.create(club=club, name="Longsword +1", value_cp=1)
    with pytest.raises(NameClash):
        enchant(ready, enchantment_line, longsword)
    enchantment_line.refresh_from_db()
    assert enchantment_line.quantity == 2


@pytest.mark.story("U140")
def test_dead_character_refused(ready, enchantment_line, longsword):
    ready.died_on = date(2026, 11, 14)
    ready.save(update_fields=["died_on"])
    with pytest.raises(LifeError, match="died on"):
        enchant(ready, enchantment_line, longsword)


@pytest.mark.story("U140")
def test_archived_character_refused(ready, enchantment_line, longsword):
    ready.archived_at = timezone.now()
    ready.shop_open = False
    ready.save(update_fields=["archived_at", "shop_open"])
    with pytest.raises(LifeError):
        enchant(ready, enchantment_line, longsword)


@pytest.mark.story("U195")
def test_locked_character_refused(locked_character, enchantment_line, longsword, always_open):
    own(locked_character, longsword)
    with pytest.raises(InventoryLocked) as exc:
        enchant(locked_character, enchantment_line, longsword)
    assert str(exc.value) == inventory_lock_reason(locked_character)


@pytest.mark.story("U221")
def test_shops_off_refused(ready, enchantment_line, longsword, club):
    set_feature(club, "shops", False)
    with pytest.raises(ShopsOff):
        enchant(ready, enchantment_line, longsword)


@pytest.mark.story("U221")
def test_closed_shop_refused(owner, enchantment_line, longsword):
    with pytest.raises(ShopClosed):
        enchant(owner, enchantment_line, longsword)


@pytest.mark.story("U221")
def test_retired_enchantment_refused(ready, enchantment_line, longsword, plus_one):
    plus_one.retired = True
    plus_one.save()
    with pytest.raises(ShopError):
        enchant(ready, enchantment_line, longsword)


@pytest.mark.story("U221")
def test_other_club_line_refused(ready, other_shop, longsword, other_club):
    e = make_enchantment(other_club, name_pattern="{base} +9", flat_cp=1)
    line = ShopEnchantment.objects.create(shop=other_shop, enchantment=e, quantity=1)
    with pytest.raises(NotStocked):
        enchant(ready, line, longsword)


@pytest.mark.story("U222")
def test_rows_filter_and_carry_junk_and_order(
    ready, enchantment_line, longsword, club, plus_one_longsword
):
    own(ready, plus_one_longsword)
    aaa = Item.objects.create(club=club, name="Aaa", value_cp=1)
    magic = Item.objects.create(club=club, name="Wand", value_cp=5, rarity="rare")
    bag = Item.objects.create(club=club, name="Bag", value_cp=1, is_container=True)
    held_out = Item.objects.create(club=club, name="Spare", value_cp=1)
    for item in (aaa, magic, bag):
        own(ready, item)
    own(ready, held_out)
    JunkMark.objects.create(character=ready, item=aaa, quantity=1)
    rows = enchantable_rows(ready, enchantment_line)
    names = [r.item.name for r in rows]
    assert names == ["Longsword", "Spare", "Aaa"]
    assert rows[-1].junk == 1
    assert enchantable_rows(None, enchantment_line) == []


@pytest.mark.story("U222")
def test_rows_carry_needed_quests(ready, enchantment_line, longsword, club):
    from quests.models import Quest, QuestRequirement

    quest = Quest.objects.create(club=club, name="Sword hunt")
    QuestRequirement.objects.create(quest=quest, item=longsword, quantity=1)
    rows = enchantable_rows(ready, enchantment_line)
    assert [q.name for q in rows[0].quests] == ["Sword hunt"]

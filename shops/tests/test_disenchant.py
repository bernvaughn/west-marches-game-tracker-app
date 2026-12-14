from datetime import date

import pytest
from django.utils import timezone

from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item
from ledger.models import LedgerEntry
from ledger.services import InsufficientItems, Line, item_quantities, record
from player_characters.life import InventoryLocked, LifeError
from player_characters.models import ItemNote, JunkMark
from shops.disenchant import removable_rows, remove_enchantment
from shops.models import ShopEnchantment
from shops.selling import ShopsOff
from shops.services import PriceChanged, ShopClosed, ShopError

pytestmark = [pytest.mark.django_db, pytest.mark.story("U223")]


@pytest.fixture
def owner(character, plus_one_longsword):
    record(character, "award", [Line(item=plus_one_longsword, quantity=1)])
    return character


@pytest.fixture
def ready(shop, always_open, enchantment_line):
    return shop


def test_swap_and_credit(owner, ready, longsword, plus_one_longsword):
    entry = remove_enchantment(owner, ready, plus_one_longsword)
    held = item_quantities(owner)
    assert held.get(plus_one_longsword.pk, 0) == 0
    assert held[longsword.pk] == 1
    assert entry.kind == "disenchanted"
    assert sum(line.coins for line in entry.lines.all()) == 500
    assert LedgerEntry.objects.filter(kind="disenchanted").count() == 1


def test_line_override_wins(owner, ready, enchantment_line, plus_one_longsword):
    enchantment_line.buy_percent = 80
    enchantment_line.save()
    entry = remove_enchantment(owner, ready, plus_one_longsword)
    assert sum(line.coins for line in entry.lines.all()) == 800


def test_zero_credit_writes_no_coin_line(owner, ready, enchantment_line, plus_one_longsword):
    enchantment_line.buy_percent = 0
    enchantment_line.save()
    entry = remove_enchantment(owner, ready, plus_one_longsword)
    assert all(line.coins == 0 for line in entry.lines.all())
    assert entry.lines.count() == 2


def test_line_quantity_unchanged(owner, ready, enchantment_line, plus_one_longsword):
    remove_enchantment(owner, ready, plus_one_longsword)
    enchantment_line.refresh_from_db()
    assert enchantment_line.quantity == 2


def test_stacked_units_floor_once(club, character, ready):
    base = Item.objects.create(
        club=club, name="Arrow", value_cp=1, is_stacked=True, value_units=10, unit_name="arrow"
    )
    enchantment = make_enchantment(club, name_pattern="{base} +7", flat_cp=7)
    ShopEnchantment.objects.create(shop=ready, enchantment=enchantment)
    arrow = make_generated_item(base, enchantment)
    record(character, "award", [Line(item=arrow, quantity=5)])
    entry = remove_enchantment(character, ready, arrow, units=3)
    assert sum(line.coins for line in entry.lines.all()) == 10  # 7*3*50//100
    held = item_quantities(character)
    assert held[arrow.pk] == 2
    assert held[base.pk] == 3


def test_retired_base_and_enchantment_still_work(
    owner, ready, longsword, plus_one, plus_one_longsword
):
    longsword.retired = True
    longsword.save()
    plus_one.retired = True
    plus_one.save()
    other = make_enchantment(ready.club, name_pattern="{base} +9x")
    ShopEnchantment.objects.create(shop=ready, enchantment=other)
    remove_enchantment(owner, ready, plus_one_longsword)
    assert item_quantities(owner)[longsword.pk] == 1


def test_junk_mark_cut_and_note_copied(owner, ready, longsword, plus_one_longsword):
    JunkMark.objects.create(character=owner, item=plus_one_longsword, quantity=1)
    ItemNote.objects.create(character=owner, item=plus_one_longsword, text="grandpa's")
    remove_enchantment(owner, ready, plus_one_longsword)
    assert not JunkMark.objects.filter(character=owner, item=plus_one_longsword).exists()
    assert ItemNote.objects.get(character=owner, item=longsword).text == "grandpa's"


def test_hand_written_item_refused(character, ready, club):
    magic = Item.objects.create(club=club, name="Ring of X", value_cp=100)
    record(character, "award", [Line(item=magic, quantity=1)])
    with pytest.raises(ShopError, match="has no base item"):
        remove_enchantment(character, ready, magic)


def test_cannot_be_removed_refused(club, character, ready, longsword):
    curse = make_enchantment(club, name_pattern="{base} cursed", cannot_be_removed=True)
    cursed = make_generated_item(longsword, curse)
    record(character, "award", [Line(item=cursed, quantity=1)])
    with pytest.raises(ShopError, match="cannot be removed"):
        remove_enchantment(character, ready, cursed)
    rows = removable_rows(character, ready)
    assert rows[0].reason == f"{cursed.name} cannot be removed."


def test_closed_shop_refused(owner, shop, enchantment_line, plus_one_longsword):
    with pytest.raises(ShopClosed):
        remove_enchantment(owner, shop, plus_one_longsword)


def test_no_live_line_refused(owner, shop, always_open, plus_one_longsword):
    with pytest.raises(ShopError, match="does not remove"):
        remove_enchantment(owner, shop, plus_one_longsword)


def test_retired_line_not_live(owner, ready, plus_one, plus_one_longsword):
    plus_one.retired = True
    plus_one.save()
    with pytest.raises(ShopError, match="does not remove"):
        remove_enchantment(owner, ready, plus_one_longsword)


def test_shops_off(club, owner, ready, plus_one_longsword, club_features_off):
    club_features_off(club, "shops")
    with pytest.raises(ShopsOff):
        remove_enchantment(owner, ready, plus_one_longsword)


def test_dead_refused(owner, ready, plus_one_longsword):
    owner.died_on = date(2026, 11, 14)
    owner.save(update_fields=["died_on", "death_note"])
    with pytest.raises(LifeError):
        remove_enchantment(owner, ready, plus_one_longsword)


def test_archived_refused(owner, ready, plus_one_longsword):
    owner.archived_at = timezone.now()
    owner.save(update_fields=["archived_at"])
    with pytest.raises(LifeError):
        remove_enchantment(owner, ready, plus_one_longsword)


def test_overdraw_refused(owner, ready, plus_one_longsword):
    with pytest.raises((InsufficientItems, ShopError)):
        remove_enchantment(owner, ready, plus_one_longsword, units=2)


def test_plain_units_two_refused(owner, ready, plus_one_longsword):
    with pytest.raises(ShopError):
        remove_enchantment(owner, ready, plus_one_longsword, units=2)


def test_other_club_refused(owner, other_shop, plus_one_longsword):
    with pytest.raises(ShopError):
        remove_enchantment(owner, other_shop, plus_one_longsword)


def test_expected_credit_mismatch(owner, ready, plus_one_longsword):
    with pytest.raises(PriceChanged):
        remove_enchantment(owner, ready, plus_one_longsword, expected_credit=1)
    assert not LedgerEntry.objects.filter(kind="disenchanted").exists()


def test_removable_rows(owner, ready, longsword, plus_one_longsword):
    (row,) = removable_rows(owner, ready)
    assert row.item == plus_one_longsword
    assert row.base == longsword
    assert row.credit == 500
    assert row.available == 1
    assert row.reason == ""


def test_locked_refused(locked_character, ready, plus_one_longsword):
    record(locked_character, "award", [Line(item=plus_one_longsword, quantity=1)])
    with pytest.raises(InventoryLocked):
        remove_enchantment(locked_character, ready, plus_one_longsword)

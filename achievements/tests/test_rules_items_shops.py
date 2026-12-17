from datetime import date, timedelta

import pytest
from django.db import transaction
from django.utils import timezone

from achievements import services
from achievements.models import AchievementState
from items.models import Item
from items.rarity import Rarity
from ledger.models import LedgerEntry, LedgerLine
from player_characters.models import Character
from player_items.models import PlayerNotice
from shops.models import Rotation, Shop

K = LedgerEntry.Kind
D1, D2 = date(2026, 3, 1), date(2026, 4, 1)


def _keys(character):
    return set(character.achievements.values_list("key", flat=True))


def _award(club, character, rarity, kind=K.AWARD, note="Loot", day=D1, qty=1):
    item = Item.objects.create(club=club, name=f"Thing {Item.objects.count()}", rarity=rarity)
    entry = LedgerEntry.objects.create(
        club=club, character=character, kind=kind, note=note, date=day
    )
    LedgerLine.objects.create(entry=entry, item=item, quantity=qty)
    return entry


def _shop(club, name, open_date=None, rotation=True):
    shop = Shop.objects.create(club=club, name=name)
    if open_date or rotation:
        rot = Rotation.objects.create(club=club, name=name, open_date=open_date or date(2020, 1, 1))
        rot.shops.add(shop)
    return shop


def _trade(club, character, shop, kind=K.PURCHASE, day=D1):
    return LedgerEntry.objects.create(
        club=club, character=character, kind=kind, shop=shop, date=day
    )


@pytest.mark.story("U535")
def test_common_magic_gives_first_only_and_rare_gives_both(club, character):
    _award(club, character, Rarity.COMMON, day=D1)
    services.sync(character)
    assert _keys(character) == {"items_first_magic"}
    assert character.achievements.get().earned_on == D1
    _award(club, character, Rarity.RARE, day=D2)
    services.sync(character)
    assert _keys(character) == {"items_first_magic", "items_rare_find"}
    assert character.achievements.get(key="items_rare_find").earned_on == D2


@pytest.mark.story("U535")
def test_mundane_and_negative_quantity_give_nothing(club, character):
    _award(club, character, "")
    _award(club, character, Rarity.RARE, kind=K.SALE, qty=-1)
    services.sync(character)
    assert _keys(character) == set()


@pytest.mark.story("U535")
@pytest.mark.parametrize(
    ("kind", "note"),
    [
        (K.AWARD, "Starting equipment: Fighter"),
        (K.AWARD, "Magic starting item"),
        (K.ADJUSTMENT, ""),
        (K.REVERSAL, ""),
    ],
)
def test_uncounted_entries_give_no_item_achievement(club, character, kind, note):
    _award(club, character, Rarity.LEGENDARY, kind=kind, note=note)
    services.sync(character)
    assert _keys(character) == set()


@pytest.mark.story("U535")
def test_reversed_award_gives_nothing(club, character):
    entry = _award(club, character, Rarity.RARE)
    LedgerEntry.objects.create(club=club, character=character, kind=K.REVERSAL, reverses=entry)
    services.sync(character)
    assert _keys(character) == set()


@pytest.mark.story("U535")
def test_every_shop_needs_a_trade_at_each_opened_shop(club, character):
    a, b = _shop(club, "A"), _shop(club, "B")
    _trade(club, character, a, K.PURCHASE, D1)
    services.sync(character)
    assert _keys(character) == set()
    _trade(club, character, b, K.SALE, D2)
    services.sync(character)
    row = character.achievements.get(key="shops_every_shop")
    assert row.earned_on == D2


@pytest.mark.story("U535")
def test_one_shop_or_unopened_shops_never_count(club, character):
    a = _shop(club, "A")
    _shop(club, "Future", open_date=timezone.localdate() + timedelta(days=30))
    _shop(club, "Loose", rotation=False)
    _trade(club, character, a)
    services.sync(character)
    assert _keys(character) == set()


@pytest.mark.story("U535")
def test_award_or_reversed_trade_does_not_count(club, character):
    a, b = _shop(club, "A"), _shop(club, "B")
    _trade(club, character, a)
    _trade(club, character, b, K.AWARD)
    undone = _trade(club, character, b, K.PURCHASE)
    LedgerEntry.objects.create(club=club, character=character, kind=K.REVERSAL, reverses=undone)
    services.sync(character)
    assert _keys(character) == set()


@pytest.mark.story("U535")
def test_other_club_records_never_count(club, other_club, character):
    a, b = _shop(club, "A"), _shop(club, "B")
    _trade(club, character, a)
    foreign = _shop(other_club, "Foreign")
    _trade(other_club, character, foreign)
    _trade(other_club, character, foreign, K.SALE)
    _award(other_club, character, Rarity.RARE)
    services.sync(character)
    assert _keys(character) == set()
    _trade(club, character, b)
    services.sync(character)
    assert _keys(character) == {"shops_every_shop"}


@pytest.mark.story("U535")
def test_other_club_shops_do_not_block(club, other_club, character):
    a, b = _shop(club, "A"), _shop(club, "B")
    _shop(other_club, "Foreign")
    _trade(club, character, a)
    _trade(club, character, b)
    services.sync(character)
    assert _keys(character) == {"shops_every_shop"}


@pytest.mark.story("U535")
def test_completing_purchase_gives_one_notice_and_backfill_none(
    club, character, django_capture_on_commit_callbacks
):
    a, b = _shop(club, "A"), _shop(club, "B")
    _trade(club, character, a)
    # Drop the sync that this setup trade queued, so it cannot absorb the one under test.
    transaction.get_connection().run_on_commit.clear()
    PlayerNotice.objects.all().delete()
    with django_capture_on_commit_callbacks(execute=True):
        with transaction.atomic():
            entry = _trade(club, character, b)
            LedgerLine.objects.create(entry=entry, coins=-5)
    notice = PlayerNotice.objects.get()
    assert "Known in every shop" in notice.text

    character.achievements.all().delete()
    AchievementState.objects.filter(character=character).delete()
    PlayerNotice.objects.all().delete()
    services.sync(character)
    assert character.achievements.get(key="shops_every_shop").backfilled
    assert PlayerNotice.objects.count() == 0
    assert Character.objects.filter(pk=character.pk).exists()

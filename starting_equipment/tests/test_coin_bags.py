"""Tests for the coin bag contract: table, band edges, fixture, model."""

import pytest

from django.core.management import call_command
from django.db.models import ProtectedError

from items.coin_range import validate_coin_range
from items.models import Item
from starting_equipment.coin_bags import COIN_BAGS, OLD_SEEDED_COINS_CP, bag_for_level
from starting_equipment.models import StartingEquipmentLevelCoins, StartingEquipmentTemplate


@pytest.mark.django_db
class BagForLevelTests:
    """bag_for_level returns the right bag for each level edge."""

    def test_level_none_is_none(self):
        assert bag_for_level(None) is None

    def test_level_zero_is_none(self):
        assert bag_for_level(0) is None

    def test_level_one_is_none(self):
        assert bag_for_level(1) is None

    def test_level_2_is_band_2_4(self):
        assert bag_for_level(2).name == "Coin Bag (Levels 2-4)"

    def test_level_4_is_band_2_4(self):
        assert bag_for_level(4).name == "Coin Bag (Levels 2-4)"

    def test_level_5_is_band_5_10(self):
        assert bag_for_level(5).name == "Coin Bag (Levels 5-10)"

    def test_level_10_is_band_5_10(self):
        assert bag_for_level(10).name == "Coin Bag (Levels 5-10)"

    def test_level_11_is_band_11_16(self):
        assert bag_for_level(11).name == "Coin Bag (Levels 11-16)"

    def test_level_16_is_band_11_16(self):
        assert bag_for_level(16).name == "Coin Bag (Levels 11-16)"

    def test_level_17_is_band_17_20(self):
        assert bag_for_level(17).name == "Coin Bag (Levels 17-20)"

    def test_level_20_is_band_17_20(self):
        assert bag_for_level(20).name == "Coin Bag (Levels 17-20)"

    def test_level_21_is_none(self):
        assert bag_for_level(21) is None


@pytest.mark.django_db
class CoinBagTableTests:
    """The COIN_BAGS table holds exact values and tiles levels 2-20."""

    def test_bag_count(self):
        assert len(COIN_BAGS) == 4

    def test_bag_names(self):
        names = [b.name for b in COIN_BAGS]
        assert names == [
            "Coin Bag (Levels 2-4)",
            "Coin Bag (Levels 5-10)",
            "Coin Bag (Levels 11-16)",
            "Coin Bag (Levels 17-20)",
        ]

    def test_level_bands(self):
        bands = [(b.min_level, b.max_level) for b in COIN_BAGS]
        assert bands == [(2, 4), (5, 10), (11, 16), (17, 20)]

    def test_coin_ranges(self):
        ranges = [(b.coins_min_cp, b.coins_max_cp, b.coins_round_cp) for b in COIN_BAGS]
        assert ranges == [
            (10_000, 25_000, None),
            (52_500, 75_000, 2_500),
            (525_000, 750_000, 25_000),
            (2_025_000, 2_250_000, 25_000),
        ]

    def test_old_seeded_values(self):
        assert OLD_SEEDED_COINS_CP == {
            "Coin Bag (Levels 2-4)": 25_000,
            "Coin Bag (Levels 5-10)": 50_000,
            "Coin Bag (Levels 11-16)": 75_000,
            "Coin Bag (Levels 17-20)": 100_000,
        }

    def test_bands_tile_2_20_with_no_gap_or_overlap(self):
        levels_covered = set()
        for bag in COIN_BAGS:
            for level in range(bag.min_level, bag.max_level + 1):
                assert level not in levels_covered, f"overlap at level {level}"
                levels_covered.add(level)
        assert levels_covered == set(range(2, 21))

    def test_each_range_passes_validate_coin_range(self):
        for bag in COIN_BAGS:
            validate_coin_range(
                bag.coins_min_cp, bag.coins_max_cp, bag.coins_round_cp
            )

    def test_coin_range_property(self):
        for bag in COIN_BAGS:
            rng = bag.coin_range
            assert rng["coins_min_cp"] == bag.coins_min_cp
            assert rng["coins_max_cp"] == bag.coins_max_cp
            assert rng["coins_round_cp"] == bag.coins_round_cp


@pytest.mark.django_db
class CoinBagFixtureTests:
    """The coin_bag_items fixture creates four items for the club."""

    def test_fixture_creates_four_items(self, club, coin_bag_items):
        assert len(coin_bag_items) == 4
        for bag in COIN_BAGS:
            assert bag.name in coin_bag_items

    def test_fixture_items_have_correct_fields(self, club, coin_bag_items):
        for bag in COIN_BAGS:
            item = coin_bag_items[bag.name]
            assert item.club == club
            assert item.name == bag.name
            assert item.value_cp == 0
            assert item.is_container
            assert item.is_coin_bag
            assert item.coins_min_cp == bag.coins_min_cp
            assert item.coins_max_cp == bag.coins_max_cp
            assert item.coins_round_cp == bag.coins_round_cp

    def test_fixture_items_scoped_to_club(self, club, other_club, coin_bag_items):
        assert Item.objects.filter(club=club).count() == 4
        assert Item.objects.filter(club=other_club).count() == 0


@pytest.mark.django_db
class CoinBagModelTests:
    """The coin_bag FK on the level row model."""

    def test_level_row_saves_with_bag(self, club, coin_bag_items):
        template = StartingEquipmentTemplate.objects.create(
            club=club,
            name="Bag Template",
            is_active=True,
        )
        bag_item = coin_bag_items["Coin Bag (Levels 2-4)"]
        row = StartingEquipmentLevelCoins.objects.create(
            template=template,
            level=2,
            coins_cp=0,
            coin_bag=bag_item,
        )
        assert row.coin_bag == bag_item

    def test_level_row_saves_with_none(self, club):
        template = StartingEquipmentTemplate.objects.create(
            club=club,
            name="None Bag Template",
            is_active=True,
        )
        row = StartingEquipmentLevelCoins.objects.create(
            template=template,
            level=3,
            coins_cp=1000,
            coin_bag=None,
        )
        assert row.coin_bag is None

    def test_deleting_bag_item_raises_protected_error(self, club, coin_bag_items):
        template = StartingEquipmentTemplate.objects.create(
            club=club,
            name="Protected Template",
            is_active=True,
        )
        bag_item = coin_bag_items["Coin Bag (Levels 2-4)"]
        StartingEquipmentLevelCoins.objects.create(
            template=template,
            level=2,
            coins_cp=0,
            coin_bag=bag_item,
        )
        with pytest.raises(ProtectedError):
            bag_item.delete()

    def test_related_name_plus_no_reverse_accessor(self, club, coin_bag_items):
        bag_item = coin_bag_items["Coin Bag (Levels 2-4)"]
        assert not hasattr(bag_item, "startingequipmentlevelcoins_set")


@pytest.mark.django_db
class MigrationCheckTests:
    """makemigrations --check is clean."""

    def test_makemigrations_check_is_clean(self):
        call_command("makemigrations", "--check", "--dry-run", "starting_equipment")

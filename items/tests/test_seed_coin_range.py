"""Tests for the seed_coin_range helper."""

import pytest
from django.core.exceptions import ValidationError

from items.models import Item
from items.seed_coin_range import COIN_RANGE_KEYS, coin_range_fields


class TestCoinRangeFields:
    """Tests for the coin_range_fields function."""

    def test_no_keys_returns_empty(self):
        """Spec with no coin range keys returns empty dict."""
        result = coin_range_fields({})
        assert result == {}

    def test_all_three_keys(self):
        """Spec with all three keys returns all three."""
        spec = {
            "coins_min_cp": 500,
            "coins_max_cp": 5000,
            "coins_round_cp": 500,
        }
        result = coin_range_fields(spec)
        assert result == spec

    def test_min_and_max_without_step(self):
        """Spec with min and max but no step returns both."""
        spec = {
            "coins_min_cp": 500,
            "coins_max_cp": 5000,
        }
        result = coin_range_fields(spec)
        assert result == spec

    def test_min_and_step_no_max_raises(self):
        """Spec with min and step but no max raises ValidationError on max."""
        spec = {
            "coins_min_cp": 500,
            "coins_round_cp": 500,
        }
        with pytest.raises(ValidationError) as exc:
            coin_range_fields(spec)
        assert "coins_max_cp" in exc.value.message_dict

    def test_max_and_step_no_min_raises(self):
        """Spec with max and step but no min raises ValidationError on min."""
        spec = {
            "coins_max_cp": 5000,
            "coins_round_cp": 500,
        }
        with pytest.raises(ValidationError) as exc:
            coin_range_fields(spec)
        assert "coins_min_cp" in exc.value.message_dict

    def test_min_above_max_raises(self):
        """Spec with min > max raises ValidationError on max."""
        spec = {
            "coins_min_cp": 5000,
            "coins_max_cp": 500,
        }
        with pytest.raises(ValidationError) as exc:
            coin_range_fields(spec)
        assert "coins_max_cp" in exc.value.message_dict

    def test_step_with_no_range_raises(self):
        """Spec with step but no min/max raises ValidationError on round."""
        spec = {
            "coins_round_cp": 500,
        }
        with pytest.raises(ValidationError) as exc:
            coin_range_fields(spec)
        assert "coins_round_cp" in exc.value.message_dict

    def test_step_lt_1_raises(self):
        """Spec with step < 1 raises ValidationError on round."""
        spec = {
            "coins_min_cp": 500,
            "coins_max_cp": 5000,
            "coins_round_cp": 0,
        }
        with pytest.raises(ValidationError) as exc:
            coin_range_fields(spec)
        assert "coins_round_cp" in exc.value.message_dict

    def test_no_multiple_of_step_in_range_raises(self):
        """Spec with step that has no multiple in [min, max] raises on round."""
        spec = {
            "coins_min_cp": 1000,
            "coins_max_cp": 1500,
            "coins_round_cp": 2000,
        }
        with pytest.raises(ValidationError) as exc:
            coin_range_fields(spec)
        assert "coins_round_cp" in exc.value.message_dict

    def test_min_not_multiple_of_step_allowed(self):
        """Spec with min not a multiple of step is allowed (first candidate is ceil)."""
        spec = {
            "coins_min_cp": 600,
            "coins_max_cp": 5000,
            "coins_round_cp": 500,
        }
        result = coin_range_fields(spec)
        assert result == spec


class TestCOIN_RANGE_KEYS:
    """Test that the constant is correct."""

    def test_keys_tuple(self):
        assert COIN_RANGE_KEYS == ("coins_min_cp", "coins_max_cp", "coins_round_cp")


@pytest.mark.django_db
class TestDemoCoinBag:
    """Tests that the demo Coin purse is seeded with a coin range."""

    def test_coin_purse_exists_with_range(self, club):
        """Demo seed creates Coin purse with coin range and is_container=True."""
        from items.containers import validate_container_config
        from items.demo import seed

        seed(club)

        bag = Item.objects.get(club=club, name="Coin purse")
        assert bag.is_container is True
        assert bag.coins_min_cp == 500  # 5 gp
        assert bag.coins_max_cp == 5000  # 50 gp
        assert bag.coins_round_cp == 500  # 5 gp

        # Validation passes
        validate_container_config(bag)

    def test_second_run_changes_nothing(self, club):
        """Re-running demo seed does not change an existing bag."""
        from items.demo import seed

        seed(club)
        bag = Item.objects.get(club=club, name="Coin purse")
        original_min = bag.coins_min_cp
        original_max = bag.coins_max_cp
        original_round = bag.coins_round_cp

        seed(club)

        bag.refresh_from_db()
        assert bag.coins_min_cp == original_min
        assert bag.coins_max_cp == original_max
        assert bag.coins_round_cp == original_round

    def test_admin_edited_range_survives(self, club):
        """An admin-edited range survives a re-run."""
        from items.demo import seed

        seed(club)
        bag = Item.objects.get(club=club, name="Coin purse")

        # Admin edits the range
        bag.coins_max_cp = 10000
        bag.save(update_fields=["coins_max_cp"])

        seed(club)

        bag.refresh_from_db()
        assert bag.coins_max_cp == 10000  # admin edit preserved

    def test_existing_coin_purse_with_slots_gets_no_range(self, club):
        """An existing Coin purse with slots gets no range added."""
        from items.demo import seed

        # Create a Coin purse with a slot (simulating an admin-added slot)
        bag = Item.objects.create(
            club=club,
            name="Coin purse",
            value_cp=1500,
            symbol="📝",
            rarity="standard",
            is_container=True,
            coins_min_cp=100,
            coins_max_cp=1000,
        )
        from items.models import ContainerSlot

        ContainerSlot.objects.create(container=bag, chance_pct=100, unknown=False, position=0)

        seed(club)

        # Range should not be changed because bag has slots
        bag.refresh_from_db()
        assert bag.coins_min_cp == 100
        assert bag.coins_max_cp == 1000


@pytest.mark.django_db
class TestShopsSeedingWithoutKeys:
    """Tests that shops seeding leaves all item ranges null."""

    def test_general_store_leaves_all_ranges_null(self, club):
        """seed_default_general_store leaves every item's coin range null."""
        from shops.seeding import seed_default_general_store

        seed_default_general_store(club)

        items_with_range = Item.objects.filter(
            club=club,
            coins_min_cp__isnull=False,
        ).exists()
        assert items_with_range is False

        items_with_max = Item.objects.filter(
            club=club,
            coins_max_cp__isnull=False,
        ).exists()
        assert items_with_max is False

        items_with_round = Item.objects.filter(
            club=club,
            coins_round_cp__isnull=False,
        ).exists()
        assert items_with_round is False


@pytest.mark.django_db
class TestStartingEquipmentSeedingWithoutKeys:
    """Tests that starting equipment seeding leaves all item ranges null
    except the four coin bag items."""

    def test_seed_starting_equipment_leaves_all_ranges_null(self, club):
        """seed_default_starting_equipment leaves every item's coin range null
        except the four coin bag items."""
        from starting_equipment.coin_bags import COIN_BAGS
        from starting_equipment.seeding import seed_default_starting_equipment

        seed_default_starting_equipment(club)

        bag_names = [b.name for b in COIN_BAGS]
        items_with_range = (
            Item.objects.filter(
                club=club,
                coins_min_cp__isnull=False,
            )
            .exclude(name__in=bag_names)
            .exists()
        )
        assert items_with_range is False
        # Verify the four coin bag items have ranges
        assert Item.objects.filter(club=club, name__in=bag_names).count() == 4


@pytest.mark.django_db
class TestNewClubSeedingWithoutKeys:
    """Tests that seed_new_club leaves all item ranges null
    except the four coin bag items."""

    def test_seed_new_club_leaves_all_ranges_null(self, club):
        """seed_new_club leaves every item's coin range null
        except the four coin bag items."""
        from accounts.club_seeding import seed_new_club
        from starting_equipment.coin_bags import COIN_BAGS

        seed_new_club(club)

        bag_names = [b.name for b in COIN_BAGS]
        items_with_range = (
            Item.objects.filter(
                club=club,
                coins_min_cp__isnull=False,
            )
            .exclude(name__in=bag_names)
            .exists()
        )
        assert items_with_range is False
        # Verify the four coin bag items have ranges
        assert Item.objects.filter(club=club, name__in=bag_names).count() == 4


@pytest.mark.django_db
class TestGearItemWithKeys:
    """Tests that shops seeding creates containers with coin ranges when keys given."""

    def test_get_or_create_gear_item_with_coin_range(self, club):
        """_get_or_create_gear_item creates a container with the range."""
        from shops.seeding import _get_or_create_gear_item

        item, created = _get_or_create_gear_item(
            club,
            "Test Coin Bag",
            1500,
            "📝",
            coins_min_cp=500,
            coins_max_cp=5000,
            coins_round_cp=500,
        )

        assert created is True
        assert item.is_container is True
        assert item.coins_min_cp == 500
        assert item.coins_max_cp == 5000
        assert item.coins_round_cp == 500

    def test_existing_item_not_overwritten(self, club):
        """An existing item is never overwritten by _get_or_create_gear_item."""
        from shops.seeding import _get_or_create_gear_item

        # Pre-create an item with different values
        Item.objects.create(
            club=club,
            name="Test Coin Bag",
            value_cp=9999,
            symbol="🧩",
            rarity="fine",
            is_container=False,
        )

        item, created = _get_or_create_gear_item(
            club,
            "Test Coin Bag",
            1500,
            "📝",
            coins_min_cp=500,
            coins_max_cp=5000,
            coins_round_cp=500,
        )

        assert created is False
        assert item.is_container is False
        assert item.coins_min_cp is None
        assert item.coins_max_cp is None
        assert item.coins_round_cp is None
        assert item.value_cp == 9999


@pytest.mark.django_db
class TestStartingEquipmentWithKeys:
    """Tests that starting equipment seeding honours ITEM_COIN_RANGES."""

    def test_create_items_honours_item_coin_ranges(self, club, monkeypatch):
        """_create_items creates items with coin ranges from ITEM_COIN_RANGES."""
        import starting_equipment.seeding as se

        # Delete any pre-existing Longsword so it gets created fresh
        Item.objects.filter(club=club, name="Longsword").delete()

        monkeypatch.setattr(
            se,
            "ITEM_COIN_RANGES",
            {
                "Longsword": {
                    "coins_min_cp": 1000,
                    "coins_max_cp": 5000,
                    "coins_round_cp": 1000,
                }
            },
        )

        se._create_items(club)

        sword = Item.objects.get(club=club, name="Longsword")
        assert sword.is_container is True
        assert sword.coins_min_cp == 1000
        assert sword.coins_max_cp == 5000
        assert sword.coins_round_cp == 1000

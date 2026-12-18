"""Tests for the starting equipment seeding service."""

import pytest

from items.models import Item
from starting_equipment.coin_bags import COIN_BAGS, bag_for_level
from starting_equipment.kits_2024_backgrounds import BACKGROUND_EQUIPMENT_2024
from starting_equipment.kits_2024_classes import CLASS_EQUIPMENT_2024
from starting_equipment.magic import DMG_MAGIC_TABLE
from starting_equipment.models import (
    MagicEntitlement,
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentLevelCoins,
    StartingEquipmentTemplate,
)
from starting_equipment.seeding import (
    BACKGROUND_EQUIPMENT,
    CATALOGUE_ITEMS,
    CLASS_EQUIPMENT,
    DEFAULT_TEMPLATE_DESCRIPTION,
    DEFAULT_TEMPLATE_NAME,
    LEGACY_TEMPLATE_DESCRIPTION,
    LEGACY_TEMPLATE_NAME,
    SeedSummary,
    StartingEquipmentSeedError,
    seed_default_starting_equipment,
)


@pytest.mark.django_db
class TestSeedDefaultStartingEquipment:
    """Tests for seed_default_starting_equipment service function."""

    def test_first_run_creates_everything(self, club):
        """First run creates template, items, entries, and level coins."""
        summary = seed_default_starting_equipment(club)

        # Check summary
        assert summary.template_created is True
        assert summary.skipped is False
        assert summary.items_created > 0
        assert summary.class_entries_created > 0
        assert summary.class_entries_updated == 0
        assert summary.background_entries_created > 0
        assert summary.background_entries_updated == 0
        assert summary.level_coins_created > 0
        assert summary.level_coins_updated == 0

        # Check templates: 2024 active, 2014 inactive
        assert summary.legacy_template_created is True
        template = StartingEquipmentTemplate.objects.get(club=club, name=DEFAULT_TEMPLATE_NAME)
        assert template.is_active is True
        assert template.description == DEFAULT_TEMPLATE_DESCRIPTION
        legacy = StartingEquipmentTemplate.objects.get(club=club, name=LEGACY_TEMPLATE_NAME)
        assert legacy.is_active is False
        assert legacy.description == LEGACY_TEMPLATE_DESCRIPTION
        assert StartingEquipmentTemplate.objects.for_club(club).count() == 2

        for tpl, class_data, bg_data in [
            (template, CLASS_EQUIPMENT_2024, BACKGROUND_EQUIPMENT_2024),
            (legacy, CLASS_EQUIPMENT, BACKGROUND_EQUIPMENT),
        ]:
            class_entries = StartingEquipmentClassEntry.objects.filter(template=tpl)
            assert class_entries.count() == len(class_data) == 12
            for class_name, data in class_data.items():
                entry = class_entries.get(class_option__name=class_name)
                assert entry.coins_cp == data["coins_cp"]
                assert entry.min_level == 1
                assert entry.max_level == 20
                assert entry.lines.count() == len(data["items"])

            bg_entries = StartingEquipmentBackgroundEntry.objects.filter(template=tpl)
            assert bg_entries.count() == len(bg_data)
            for bg_name, data in bg_data.items():
                entry = bg_entries.get(background_option__name=bg_name)
                assert entry.coins_cp == data["coins_cp"]
                assert entry.lines.count() == len(data["items"])

        # Check level coins - rows for levels 2-20 with coin_bag and coins_cp=0
        level_coins = StartingEquipmentLevelCoins.objects.filter(template=template)
        assert level_coins.count() == 19  # levels 2-20
        assert StartingEquipmentLevelCoins.objects.filter(template=legacy).count() == 19
        for level in range(2, 21):
            lc = level_coins.get(level=level)
            assert lc.coins_cp == 0
            assert lc.coin_bag is not None
            expected_bag = bag_for_level(level)
            assert lc.coin_bag.name == expected_bag.name

        # Check items were created
        # Count unique items across class and background equipment, plus pack contents
        # Use case-insensitive deduplication since seed_pack reuses by name__iexact
        from items.pack_seeding import PACKS, slot_options

        expected_items_lower = set()
        for class_data in CLASS_EQUIPMENT.values():
            for item_data in class_data["items"]:
                expected_items_lower.add(item_data[0].lower())
        for bg_data in BACKGROUND_EQUIPMENT.values():
            for item_data in bg_data["items"]:
                expected_items_lower.add(item_data[0].lower())
        for kit in [*CLASS_EQUIPMENT_2024.values(), *BACKGROUND_EQUIPMENT_2024.values()]:
            for item_data in kit["items"]:
                expected_items_lower.add(item_data[0].lower())
        for item_data in CATALOGUE_ITEMS:
            expected_items_lower.add(item_data[0].lower())
        # Add pack content items (case-insensitive matching via name__iexact)
        for contents in PACKS.values():
            for entry in contents:
                for content_name, *_ in slot_options(entry):
                    expected_items_lower.add(content_name.lower())
        # Add the four coin bag items
        for bag in COIN_BAGS:
            expected_items_lower.add(bag.name.lower())
        items = Item.objects.for_club(club).all()
        actual_items_lower = {item.name.lower() for item in items}
        assert len(actual_items_lower) == len(expected_items_lower)

    def test_second_run_skipped_when_not_forced(self, club):
        """Second run without force returns skipped=True and creates nothing."""
        # First run
        summary1 = seed_default_starting_equipment(club)
        assert summary1.template_created is True

        # Record counts after first run
        template_count = StartingEquipmentTemplate.objects.for_club(club).count()
        class_entry_count = StartingEquipmentClassEntry.objects.for_club(club).count()
        bg_entry_count = StartingEquipmentBackgroundEntry.objects.for_club(club).count()
        class_line_count = StartingEquipmentClassLine.objects.for_club(club).count()
        bg_line_count = StartingEquipmentBackgroundLine.objects.for_club(club).count()
        level_coins_count = StartingEquipmentLevelCoins.objects.for_club(club).count()
        item_count = Item.objects.for_club(club).count()

        # Second run
        summary2 = seed_default_starting_equipment(club)

        # Check summary
        assert summary2.template_created is False
        assert summary2.skipped is True
        assert summary2.items_created == 0
        assert summary2.class_entries_created == 0
        assert summary2.class_entries_updated == 0
        assert summary2.background_entries_created == 0
        assert summary2.background_entries_updated == 0
        assert summary2.level_coins_created == 0
        assert summary2.level_coins_updated == 0

        # Check counts unchanged
        assert StartingEquipmentTemplate.objects.for_club(club).count() == template_count
        assert StartingEquipmentClassEntry.objects.for_club(club).count() == class_entry_count
        assert StartingEquipmentBackgroundEntry.objects.for_club(club).count() == bg_entry_count
        assert StartingEquipmentClassLine.objects.for_club(club).count() == class_line_count
        assert StartingEquipmentBackgroundLine.objects.for_club(club).count() == bg_line_count
        assert StartingEquipmentLevelCoins.objects.for_club(club).count() == level_coins_count
        assert Item.objects.for_club(club).count() == item_count

    def test_edited_item_untouched_on_rerun(self, club):
        """Pre-existing edited item is not modified on rerun without force."""
        # First run
        seed_default_starting_equipment(club)

        # Edit an item
        item = Item.objects.for_club(club).get(name="Greataxe")
        item.value_cp = 9999
        item.symbol = "⚔️"
        item.save()

        # Second run without force
        summary = seed_default_starting_equipment(club)
        assert summary.skipped is True

        # Item should be unchanged
        item.refresh_from_db()
        assert item.value_cp == 9999
        assert item.symbol == "⚔️"

    def test_edited_item_untouched_with_fresh_template(self, club):
        """Edited item is not modified when creating a fresh template with force=True."""
        # First run
        seed_default_starting_equipment(club)

        # Edit an item
        item = Item.objects.for_club(club).get(name="Greataxe")
        item.value_cp = 9999
        item.symbol = "⚔️"
        item.save()

        # Create a NEW template with force=True (should not affect items)
        summary = seed_default_starting_equipment(club, name="Fresh Template", force=True)
        assert summary.template_created is True
        assert summary.skipped is False

        # Item should be unchanged (get_or_create never updates items)
        item.refresh_from_db()
        assert item.value_cp == 9999
        assert item.symbol == "⚔️"

    def test_force_updates_entries(self, club):
        """force=True updates existing entries and lines."""
        # First run
        seed_default_starting_equipment(club, name=LEGACY_TEMPLATE_NAME)

        # Modify some entries
        StartingEquipmentTemplate.objects.get(club=club, name=LEGACY_TEMPLATE_NAME)

        # Change class entry coins
        fighter_entry = StartingEquipmentClassEntry.objects.for_club(club).get(
            class_option__name="Fighter"
        )
        fighter_entry.coins_cp = 999
        fighter_entry.save()

        # Change a line quantity
        longsword_line = (
            StartingEquipmentClassLine.objects.for_club(club)
            .filter(class_entry=fighter_entry, item__name="Longsword")
            .first()
        )
        longsword_line.quantity = 5
        longsword_line.save()

        # Change level coins
        lc = StartingEquipmentLevelCoins.objects.for_club(club).get(level=5)
        lc.coins_cp = 12345
        lc.coin_bag = None
        lc.save()

        # Run with force=True
        summary = seed_default_starting_equipment(club, name=LEGACY_TEMPLATE_NAME, force=True)

        # Check updated counts
        assert summary.template_created is False
        assert summary.skipped is False
        assert summary.class_entries_updated > 0
        assert summary.level_coins_updated > 0

        # Verify values restored
        fighter_entry.refresh_from_db()
        assert fighter_entry.coins_cp == 500  # Original value from CLASS_EQUIPMENT

        longsword_line.refresh_from_db()
        assert longsword_line.quantity == 1  # Original value

        lc.refresh_from_db()
        assert lc.coins_cp == 0  # Now always 0
        assert lc.coin_bag is not None
        expected_bag = bag_for_level(5)
        assert lc.coin_bag.name == expected_bag.name

        # No new rows created
        assert StartingEquipmentClassEntry.objects.for_club(club).count() == 12  # 12 classes
        assert StartingEquipmentLevelCoins.objects.for_club(club).count() == 19  # levels 2-20

    def test_duplicate_items_raises_error(self, club):
        """Duplicate item names raise StartingEquipmentSeedError."""
        # First run to create items
        seed_default_starting_equipment(club)

        # Create a duplicate item manually
        Item.objects.create(
            club=club,
            name="Greataxe",  # Already exists
            value_cp=100,
            symbol="⚔️",
        )

        # Should raise error
        with pytest.raises(StartingEquipmentSeedError) as exc_info:
            seed_default_starting_equipment(club, name="New Template", force=True)

        assert "Multiple items named 'Greataxe'" in str(exc_info.value)

        # Nothing committed for the new template (atomic)
        assert (
            StartingEquipmentTemplate.objects.for_club(club).filter(name="New Template").count()
            == 0
        )

    def test_club_isolation(self, club, other_club):
        """Seeding club A creates no rows for club B."""
        # Seed club A
        seed_default_starting_equipment(club)

        # Check club B has nothing
        assert StartingEquipmentTemplate.objects.for_club(other_club).count() == 0
        assert Item.objects.for_club(other_club).count() == 0
        assert StartingEquipmentClassEntry.objects.for_club(other_club).count() == 0
        assert StartingEquipmentBackgroundEntry.objects.for_club(other_club).count() == 0
        assert StartingEquipmentLevelCoins.objects.for_club(other_club).count() == 0

    def test_custom_name_creates_second_template(self, club):
        """Custom name creates a second template with its own entries."""
        # First template
        summary1 = seed_default_starting_equipment(club, name="First Template")
        assert summary1.template_created is True

        # Second template with custom name
        summary2 = seed_default_starting_equipment(club, name="Second Template")
        assert summary2.template_created is True
        assert summary2.skipped is False

        # Both templates exist
        templates = StartingEquipmentTemplate.objects.for_club(club).all()
        assert templates.count() == 2
        names = {t.name for t in templates}
        assert "First Template" in names
        assert "Second Template" in names

        # Second template has its own entries
        t2 = templates.get(name="Second Template")
        class_entries = t2.class_entries.all()
        assert class_entries.count() == 12  # All classes

    def test_seed_summary_fields(self, club):
        """SeedSummary contains all expected fields with correct types."""
        summary = seed_default_starting_equipment(club)

        assert isinstance(summary, SeedSummary)
        assert isinstance(summary.template_created, bool)
        assert isinstance(summary.skipped, bool)
        assert isinstance(summary.items_created, int)
        assert isinstance(summary.class_entries_created, int)
        assert isinstance(summary.class_entries_updated, int)
        assert isinstance(summary.background_entries_created, int)
        assert isinstance(summary.background_entries_updated, int)
        assert isinstance(summary.level_coins_created, int)
        assert isinstance(summary.level_coins_updated, int)

    def test_force_updates_background_entries(self, club):
        """force=True updates background entry coins and lines."""
        seed_default_starting_equipment(club, name=LEGACY_TEMPLATE_NAME)

        # Modify background entry
        StartingEquipmentTemplate.objects.get(club=club, name=LEGACY_TEMPLATE_NAME)
        acolyte = StartingEquipmentBackgroundEntry.objects.for_club(club).get(
            background_option__name="Acolyte"
        )
        acolyte.coins_cp = 999
        acolyte.save()

        # Modify a line
        holy_symbol_line = (
            StartingEquipmentBackgroundLine.objects.for_club(club)
            .filter(background_entry=acolyte, item__name="Amulet (Holy Symbol)")
            .first()
        )
        holy_symbol_line.quantity = 5
        holy_symbol_line.save()

        # Run with force
        summary = seed_default_starting_equipment(club, name=LEGACY_TEMPLATE_NAME, force=True)

        assert summary.background_entries_updated > 0

        acolyte.refresh_from_db()
        assert acolyte.coins_cp == 1500  # Original

        holy_symbol_line.refresh_from_db()
        assert holy_symbol_line.quantity == 1  # Original

    def test_magic_entitlements_created_on_first_run(self, club):
        """First run creates magic entitlement rows matching DMG_MAGIC_TABLE."""
        summary = seed_default_starting_equipment(club)

        assert summary.magic_entitlements_created == len(DMG_MAGIC_TABLE)
        assert summary.magic_entitlements_updated == 0

        template = StartingEquipmentTemplate.objects.get(club=club, name=DEFAULT_TEMPLATE_NAME)
        entitlements = MagicEntitlement.objects.filter(template=template).all()
        assert entitlements.count() == len(DMG_MAGIC_TABLE)

        # Check each DMG table row exists
        for min_level, max_level, rarity, count in DMG_MAGIC_TABLE:
            ent = entitlements.get(min_level=min_level, max_level=max_level, rarity=rarity.value)
            assert ent.count == count

    def test_magic_entitlements_skipped_on_second_run(self, club):
        """Second run without force adds no magic entitlement rows."""
        # First run
        summary1 = seed_default_starting_equipment(club)
        assert summary1.magic_entitlements_created == len(DMG_MAGIC_TABLE)

        # Second run
        summary2 = seed_default_starting_equipment(club)
        assert summary2.skipped is True
        assert summary2.magic_entitlements_created == 0
        assert summary2.magic_entitlements_updated == 0

        # Count unchanged
        template = StartingEquipmentTemplate.objects.get(club=club, name=DEFAULT_TEMPLATE_NAME)
        assert MagicEntitlement.objects.filter(template=template).count() == len(DMG_MAGIC_TABLE)

    def test_force_updates_magic_entitlements(self, club):
        """force=True updates magic entitlement counts."""
        seed_default_starting_equipment(club)

        # Modify an entitlement
        template = StartingEquipmentTemplate.objects.get(club=club, name=DEFAULT_TEMPLATE_NAME)
        ent = MagicEntitlement.objects.filter(template=template, min_level=5, max_level=10).first()
        ent.count = 99
        ent.save()

        # Run with force
        summary = seed_default_starting_equipment(club, force=True)

        assert summary.magic_entitlements_updated > 0
        assert summary.magic_entitlements_created == 0

        # Verify restored to DMG value
        ent.refresh_from_db()
        for min_level, max_level, rarity, count in DMG_MAGIC_TABLE:
            if (
                min_level == ent.min_level
                and max_level == ent.max_level
                and rarity.value == ent.rarity
            ):
                assert ent.count == count
                break

    def test_magic_entitlements_seed_summary_fields(self, club):
        """SeedSummary includes magic_entitlements_created and updated fields."""
        summary = seed_default_starting_equipment(club)

        assert isinstance(summary.magic_entitlements_created, int)
        assert isinstance(summary.magic_entitlements_updated, int)
        assert summary.magic_entitlements_created == len(DMG_MAGIC_TABLE)
        assert summary.magic_entitlements_updated == 0

    def test_force_updates_level_coins(self, club):
        """force=True updates level coins."""
        seed_default_starting_equipment(club, name=LEGACY_TEMPLATE_NAME)

        # Modify level coins
        lc = StartingEquipmentLevelCoins.objects.for_club(club).get(level=10)
        lc.coins_cp = 99999
        lc.coin_bag = None
        lc.save()

        # Run with force
        summary = seed_default_starting_equipment(club, name=LEGACY_TEMPLATE_NAME, force=True)

        assert summary.level_coins_updated > 0

        lc.refresh_from_db()
        assert lc.coins_cp == 0  # Now always 0
        assert lc.coin_bag is not None
        expected_bag = bag_for_level(10)
        assert lc.coin_bag.name == expected_bag.name

    def test_no_duplicate_item_names_per_club(self, club):
        """Seeded items have no duplicate names within a club."""
        from django.db.models import Count

        seed_default_starting_equipment(club)

        # Check for duplicate item names within the club
        dupes = Item.objects.for_club(club).values("name").annotate(c=Count("id")).filter(c__gt=1)
        assert not dupes.exists(), f"Duplicate item names found: {list(dupes)}"

    # New tests for coin bags

    def test_four_bag_items_exist_per_club(self, club):
        """Four bag items exist per club with value 0, is_container,
        is_coin_bag, and COIN_BAGS range."""
        seed_default_starting_equipment(club)

        for bag in COIN_BAGS:
            item = Item.objects.for_club(club).get(name=bag.name)
            assert item.value_cp == 0
            assert item.is_container is True
            assert item.is_coin_bag is True
            assert item.coins_min_cp == bag.coins_min_cp
            assert item.coins_max_cp == bag.coins_max_cp
            assert item.coins_round_cp == bag.coins_round_cp

    def test_bag_items_created_on_skipped_run_for_club_lacking_them(self, club):
        """Bag items are created on a skipped (second, non-force) run for a club that lacks them."""
        # First run creates everything
        seed_default_starting_equipment(club)

        # Delete the level_coins rows first (they reference the bags via PROTECT)
        StartingEquipmentLevelCoins.objects.for_club(club).delete()
        # Delete the bag items
        Item.objects.for_club(club).filter(name__in=[b.name for b in COIN_BAGS]).delete()

        # Second run without force (template exists, so skipped)
        summary = seed_default_starting_equipment(club)
        assert summary.skipped is True

        # Bag items should be recreated because _create_items runs every time
        for bag in COIN_BAGS:
            item = Item.objects.for_club(club).get(name=bag.name)
            assert item.is_coin_bag is True
        # Level coins are NOT recreated on skipped run (function returns early)
        assert StartingEquipmentLevelCoins.objects.for_club(club).count() == 0

    def test_bag_items_are_club_scoped(self, club, other_club):
        """Bag items are club-scoped (other club untouched)."""
        seed_default_starting_equipment(club)

        # Club A has the bags
        for bag in COIN_BAGS:
            assert Item.objects.for_club(club).filter(name=bag.name).exists()

        # Club B has nothing
        for bag in COIN_BAGS:
            assert not Item.objects.for_club(other_club).filter(name=bag.name).exists()

    def test_level_rows_at_band_edges(self, club):
        """Rows at levels 1, 2, 4, 5, 10, 11, 16, 17, 20 have correct bags and coins_cp=0."""
        seed_default_starting_equipment(club, name=LEGACY_TEMPLATE_NAME)

        # Level 1 has no row
        assert not StartingEquipmentLevelCoins.objects.for_club(club).filter(level=1).exists()

        # Check band edges
        test_levels = [2, 4, 5, 10, 11, 16, 17, 20]
        for level in test_levels:
            lc = StartingEquipmentLevelCoins.objects.for_club(club).get(level=level)
            assert lc.coins_cp == 0
            assert lc.coin_bag is not None
            expected_bag = bag_for_level(level)
            assert lc.coin_bag.name == expected_bag.name

    def test_second_run_and_forced_second_run_add_no_items_or_rows(self, club):
        """Second run and forced second run add no items or rows."""
        # First run
        seed_default_starting_equipment(club)
        item_count_1 = Item.objects.for_club(club).count()
        level_coins_count_1 = StartingEquipmentLevelCoins.objects.for_club(club).count()

        # Second run without force
        seed_default_starting_equipment(club)
        assert Item.objects.for_club(club).count() == item_count_1
        assert StartingEquipmentLevelCoins.objects.for_club(club).count() == level_coins_count_1

        # Forced second run
        seed_default_starting_equipment(club, force=True)
        assert Item.objects.for_club(club).count() == item_count_1
        assert StartingEquipmentLevelCoins.objects.for_club(club).count() == level_coins_count_1

    def test_existing_same_name_item_not_overwritten(self, club):
        """An existing same-name item is not overwritten."""
        # First run
        seed_default_starting_equipment(club)

        # Edit a bag item
        bag_item = Item.objects.for_club(club).get(name="Coin Bag (Levels 2-4)")
        bag_item.value_cp = 9999
        bag_item.save()

        # Second run with force
        seed_default_starting_equipment(club, force=True)

        # Item should be unchanged (get_or_create never updates items)
        bag_item.refresh_from_db()
        assert bag_item.value_cp == 9999

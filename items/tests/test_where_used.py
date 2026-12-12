"""Tests for items.where_used: item_usage() and usage_warnings()."""

import pytest

from accounts.models import Membership, User
from items.tests.factories import add_slot, make_container
from items.where_used import item_usage, usage_warnings
from player_characters.models import Character, JunkMark

pytestmark = [pytest.mark.django_db]


# ---- item_usage ----


def test_item_usage_empty_for_unused_item(club, item):
    """An unused item returns an empty report with zero totals."""
    report = item_usage(club, item, can_see_gm=False)

    assert report["total_references"] == 0
    assert report["container_slots"] == []
    assert report["container_slots_total"] == 0
    assert report["shop_stock"] == []
    assert report["shop_stock_total"] == 0
    assert report["quest_requirements"] == []
    assert report["quest_requirements_total"] == 0
    assert report["quest_rewards"] == []
    assert report["quest_rewards_total"] == 0
    assert report["downtime_rewards"] == []
    assert report["downtime_rewards_total"] == 0
    assert report["starting_equipment"] == []
    assert report["starting_equipment_total"] == 0
    assert report["counts"]["characters_holding"] == 0
    assert report["counts"]["stalls"] == 0


def test_item_usage_refuses_other_club(club, other_club, item):
    """item_usage refuses when item belongs to a different club."""
    report = item_usage(other_club, item, can_see_gm=False)
    assert report["total_references"] == 0
    assert report["container_slots"] == []
    assert report["shop_stock"] == []
    assert report["quest_requirements"] == []
    assert report["quest_rewards"] == []
    assert report["downtime_rewards"] == []
    assert report["starting_equipment"] == []


def test_item_usage_excludes_other_club_references(club, other_club, item):
    """References in other clubs are not listed."""
    from shops.models import Shop, ShopStock

    shop = Shop.objects.create(
        club=other_club,
        name="Other Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
        street_position=0,
        symbol="",
        sell_percent=100,
        buy_percent=50,
    )
    ShopStock.objects.create(shop=shop, item=item, quantity=1)

    report = item_usage(club, item, can_see_gm=False)
    assert report["shop_stock_total"] == 0
    assert report["shop_stock"] == []


def test_item_usage_container_slots(club, item):
    """Container slot references appear with names and ids."""
    container = make_container(club, name="Loot Crate")
    add_slot(container, [(item, 1, 2, 1)], chance_pct=50)

    report = item_usage(club, item, can_see_gm=True)

    assert report["container_slots_total"] == 1
    assert len(report["container_slots"]) == 1
    row = report["container_slots"][0]
    assert row["container_id"] == container.pk
    assert row["container_name"] == "Loot Crate"
    assert row["chance_pct"] == 50
    assert row["unknown"] is False
    assert len(row["options"]) == 1
    assert row["options"][0]["item_id"] == item.pk
    assert row["options"][0]["item_name"] == item.name


def test_item_usage_unknown_slot_hidden_for_non_gm(club, item):
    """An unknown=True slot is hidden for non-GM callers."""
    container = make_container(club, name="Mystery Box")
    add_slot(container, [(item, 1, 1, 1)], chance_pct=100, unknown=True)

    report_non_gm = item_usage(club, item, can_see_gm=False)
    # Non-GM total should EXCLUDE unknown slots (fixed leak)
    assert report_non_gm["container_slots_total"] == 0
    assert report_non_gm["container_slots"] == []

    report_gm = item_usage(club, item, can_see_gm=True)
    # GM total should INCLUDE unknown slots
    assert report_gm["container_slots_total"] == 1
    assert len(report_gm["container_slots"]) == 1


def test_item_usage_unknown_slot_no_warning_for_non_gm(club, item):
    """usage_warnings returns [] when only unknown slots exist for non-GM."""
    from items.where_used import usage_warnings

    container = make_container(club, name="Mystery Box")
    add_slot(container, [(item, 1, 1, 1)], chance_pct=100, unknown=True)

    # Non-GM should get no warnings (unknown slots filtered out)
    warnings = usage_warnings(club, "item_retire", {"name": item.name}, can_see_gm=False)
    assert warnings == []

    # GM should get warnings (unknown slots visible)
    warnings_gm = usage_warnings(club, "item_retire", {"name": item.name}, can_see_gm=True)
    assert len(warnings_gm) == 1
    assert "container loot slot" in warnings_gm[0]


def test_item_usage_shop_stock(club, item):
    """Shop stock references appear with names and ids."""
    from shops.models import Shop, ShopStock

    shop = Shop.objects.create(
        club=club,
        name="Ye Olde Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
        street_position=0,
        symbol="",
        sell_percent=100,
        buy_percent=50,
    )
    ShopStock.objects.create(shop=shop, item=item, quantity=5)

    report = item_usage(club, item, can_see_gm=False)

    assert report["shop_stock_total"] == 1
    assert len(report["shop_stock"]) == 1
    row = report["shop_stock"][0]
    assert row["shop_id"] == shop.pk
    assert row["shop_name"] == "Ye Olde Shop"
    assert row["quantity"] == 5


def test_item_usage_quest_requirements(club, item):
    """Quest requirement references appear with names and ids."""
    from quests.models import Quest, QuestRequirement

    quest = Quest.objects.create(
        club=club,
        name="Find the Thing",
        description="",
        start_date=None,
        end_date=None,
    )
    QuestRequirement.objects.create(quest=quest, item=item, quantity=3)

    report = item_usage(club, item, can_see_gm=False)

    assert report["quest_requirements_total"] == 1
    assert len(report["quest_requirements"]) == 1
    row = report["quest_requirements"][0]
    assert row["quest_id"] == quest.pk
    assert row["quest_name"] == "Find the Thing"
    assert row["quantity"] == 3


def test_item_usage_quest_rewards(club, item):
    """Quest reward references appear with names and ids."""
    from quests.models import Quest, QuestReward

    quest = Quest.objects.create(
        club=club,
        name="Reward Quest",
        description="",
        start_date=None,
        end_date=None,
    )
    QuestReward.objects.create(quest=quest, item=item, quantity=1, coins=100)

    report = item_usage(club, item, can_see_gm=False)

    assert report["quest_rewards_total"] == 1
    assert len(report["quest_rewards"]) == 1
    row = report["quest_rewards"][0]
    assert row["quest_id"] == quest.pk
    assert row["quest_name"] == "Reward Quest"
    assert row["quantity"] == 1
    assert row["coins"] == 100


def test_item_usage_25_row_cap(club, item):
    """Each list is capped at 25 rows with total reflecting true count."""
    container = make_container(club, name="Big Crate")
    for i in range(30):
        add_slot(container, [(item, 1, 1, 1)], chance_pct=100, position=i)

    report = item_usage(club, item, can_see_gm=True)

    assert report["container_slots_total"] == 30
    assert len(report["container_slots"]) == 25


def test_item_usage_counts(club, item):
    """Aggregate counts appear in counts section."""
    from ledger.models import LedgerEntry, LedgerLine

    user = User.objects.create_user("p@test.com", password="pw", display_name="P")
    membership = Membership.objects.create(user=user, club=club)
    char = Character.objects.create(club=club, owner=membership, name="Hero")
    entry = LedgerEntry.objects.create(club=club, character=char, kind="award")
    LedgerLine.objects.create(entry=entry, item=item, quantity=2)

    # Stalls via JunkMark
    JunkMark.objects.create(character=char, item=item, quantity=1)

    report = item_usage(club, item, can_see_gm=False)

    assert report["counts"]["characters_holding"] == 1
    assert report["counts"]["units_held"] == 2
    assert report["counts"]["stalls"] == 1


# ---- usage_warnings ----


def test_usage_warnings_empty_for_unused_item(club, item):
    """An unused item produces no warnings."""
    result = usage_warnings(club, "item_retire", {"name": item.name}, can_see_gm=False)
    assert result == []


def test_usage_warnings_retire_with_references(club, item):
    """Retiring an item with references produces warnings."""
    from shops.models import Shop, ShopStock

    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
        street_position=0,
        symbol="",
        sell_percent=100,
        buy_percent=50,
    )
    ShopStock.objects.create(shop=shop, item=item, quantity=1)

    result = usage_warnings(club, "item_retire", {"name": item.name}, can_see_gm=False)
    assert len(result) == 1
    assert "Retiring" in result[0]
    assert item.name in result[0]
    assert "shop stock" in result[0]


def test_usage_warnings_update_no_rename_no_warning(club, item):
    """A plain update (no new_name) produces no warnings."""
    result = usage_warnings(club, "item_update", {"name": item.name}, can_see_gm=False)
    assert result == []


def test_usage_warnings_update_rename_no_change_no_warning(club, item):
    """A rename to the same name (case-insensitive) produces no warnings."""
    result = usage_warnings(
        club, "item_update", {"name": item.name, "new_name": item.name}, can_see_gm=False
    )
    assert result == []


def test_usage_warnings_update_rename_different_name(club, item):
    """A rename to a different name produces warnings."""
    from shops.models import Shop, ShopStock

    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
        street_position=0,
        symbol="",
        sell_percent=100,
        buy_percent=50,
    )
    ShopStock.objects.create(shop=shop, item=item, quantity=1)

    result = usage_warnings(
        club, "item_update", {"name": item.name, "new_name": "New Name"}, can_see_gm=False
    )
    assert len(result) == 1
    assert "Renaming" in result[0]
    assert item.name in result[0]
    assert "New Name" in result[0]


def test_usage_warnings_other_club_item(club, other_club, item):
    """An item from another club produces no warnings."""
    result = usage_warnings(other_club, "item_retire", {"name": item.name}, can_see_gm=False)
    assert result == []


def test_usage_warnings_unknown_kind(club, item):
    """An unknown kind returns empty warnings."""
    result = usage_warnings(club, "shop_create", {"name": "Test"}, can_see_gm=False)
    assert result == []


def test_usage_warnings_empty_name(club):
    """An empty name returns empty warnings."""
    result = usage_warnings(club, "item_retire", {"name": ""}, can_see_gm=False)
    assert result == []


def test_item_usage_downtime_reward_and_starting_equipment_rows(club, item):
    """Downtime reward, class line, background line, and magic option rows
    appear with names and ids."""
    from django.utils import timezone
    from character_options.models import CharacterClass, Background
    from downtime.models import DowntimeAction, DowntimeEntry, DowntimeEntryItem
    from starting_equipment.models import (
        StartingEquipmentTemplate,
        StartingEquipmentClassEntry,
        StartingEquipmentClassLine,
        StartingEquipmentBackgroundEntry,
        StartingEquipmentBackgroundLine,
        MagicItemStartingOption,
    )

    # Downtime reward
    action = DowntimeAction.objects.create(
        club=club, name="Work", description="", cost=1, start_date=None, end_date=None
    )
    entry = DowntimeEntry.objects.create(action=action, label="Good", weight=1, coins=0, order=0)
    DowntimeEntryItem.objects.create(entry=entry, item=item, quantity=2)

    # Starting equipment: class line
    template = StartingEquipmentTemplate.objects.create(club=club, name="Template", is_active=True)
    char_class = CharacterClass.objects.create(club=club, name="Fighter")
    class_entry = StartingEquipmentClassEntry.objects.create(
        template=template, class_option=char_class, min_level=1, max_level=20, coins_cp=100
    )
    StartingEquipmentClassLine.objects.create(
        class_entry=class_entry, item=item, quantity=1, is_choice=False
    )

    # Starting equipment: background line
    bg = Background.objects.create(club=club, name="Soldier")
    bg_entry = StartingEquipmentBackgroundEntry.objects.create(
        template=template, background_option=bg, coins_cp=50
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=bg_entry, item=item, quantity=1, is_choice=True, choice_group="A"
    )

    # Starting equipment: magic option
    MagicItemStartingOption.objects.create(
        template=template, item=item, max_per_character=1
    )

    report = item_usage(club, item, can_see_gm=True)

    # Downtime reward row
    assert report["downtime_rewards_total"] == 1
    assert len(report["downtime_rewards"]) == 1
    dr = report["downtime_rewards"][0]
    assert dr["action_id"] == action.pk
    assert dr["action_name"] == "Work"
    assert dr["entry_id"] == entry.pk
    assert dr["entry_label"] == "Good"
    assert dr["quantity"] == 2

    # Starting equipment rows (class, background, magic_option)
    assert report["starting_equipment_total"] == 3
    assert len(report["starting_equipment"]) == 3

    # Find each type
    types_found = {se["type"] for se in report["starting_equipment"]}
    assert types_found == {"class", "background", "magic_option"}

    # Class line
    class_row = next(se for se in report["starting_equipment"] if se["type"] == "class")
    assert class_row["template_id"] == template.pk
    assert class_row["template_name"] == "Template"
    assert class_row["class_or_background_name"] == "Fighter"
    assert class_row["quantity"] == 1
    assert class_row["is_choice"] is False

    # Background line
    bg_row = next(se for se in report["starting_equipment"] if se["type"] == "background")
    assert bg_row["template_id"] == template.pk
    assert bg_row["template_name"] == "Template"
    assert bg_row["class_or_background_name"] == "Soldier"
    assert bg_row["quantity"] == 1
    assert bg_row["is_choice"] is True
    assert bg_row["choice_group"] == "A"

    # Magic option
    magic_row = next(se for se in report["starting_equipment"] if se["type"] == "magic_option")
    assert magic_row["template_id"] == template.pk
    assert magic_row["template_name"] == "Template"
    assert magic_row["class_or_background_name"] is None
    assert magic_row["quantity"] == 1
    assert magic_row["is_choice"] is False

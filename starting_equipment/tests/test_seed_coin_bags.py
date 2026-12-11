"""The seed_coin_bags catch-up command (story U203)."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from accounts.models import Club
from items.models import Item
from starting_equipment.coin_bags import COIN_BAGS, OLD_SEEDED_COINS_CP
from starting_equipment.models import StartingEquipmentLevelCoins, StartingEquipmentTemplate

pytestmark = [pytest.mark.django_db]


def run(club, apply=False, all_clubs=False):
    out = StringIO()
    args = ["seed_coin_bags"]
    if all_clubs:
        args.append("--all")
    else:
        args += ["--club", club.slug]
    if apply:
        args.append("--apply")
    call_command(*args, stdout=out)
    return out.getvalue()


def level_rows(club):
    """{template_name: {level: coins_cp}} for every level row in the club."""
    result = {}
    for row in (
        StartingEquipmentLevelCoins.objects.filter(template__club=club)
        .order_by("template__name", "level")
        .values("template__name", "level", "coins_cp")
    ):
        result.setdefault(row["template__name"], {})[row["level"]] = row["coins_cp"]
    return result


def bag_items(club):
    """{name: item} for every coin bag item in the club."""
    return {
        row["name"]: row
        for row in Item.objects.filter(club=club, name__in=[b.name for b in COIN_BAGS]).values(
            "name", "value_cp", "is_container", "coins_min_cp", "coins_max_cp", "coins_round_cp"
        )
    }


def old_level_row(template, level, band_name):
    """Create a level row holding the old seeded value for a band."""
    return StartingEquipmentLevelCoins.objects.create(
        template=template,
        level=level,
        coins_cp=OLD_SEEDED_COINS_CP[band_name],
    )


def test_dry_run_writes_nothing(club, template):
    """A dry run reports what it would do but writes nothing to the DB."""
    old_level_row(template, 3, "Coin Bag (Levels 2-4)")
    old_level_row(template, 8, "Coin Bag (Levels 5-10)")

    before_items = bag_items(club)
    before_rows = level_rows(club)
    out = run(club)

    assert "DRY RUN" in out
    assert bag_items(club) == before_items
    assert level_rows(club) == before_rows


def test_apply_creates_bags_and_converts_rows(club, template):
    """Apply creates four bag items and converts rows at band edges."""
    old_level_row(template, 2, "Coin Bag (Levels 2-4)")
    old_level_row(template, 4, "Coin Bag (Levels 2-4)")
    old_level_row(template, 5, "Coin Bag (Levels 5-10)")
    old_level_row(template, 10, "Coin Bag (Levels 5-10)")
    old_level_row(template, 11, "Coin Bag (Levels 11-16)")
    old_level_row(template, 16, "Coin Bag (Levels 11-16)")
    old_level_row(template, 17, "Coin Bag (Levels 17-20)")
    old_level_row(template, 20, "Coin Bag (Levels 17-20)")

    run(club, apply=True)

    items = bag_items(club)
    assert len(items) == 4
    for bag in COIN_BAGS:
        item = items[bag.name]
        assert item["value_cp"] == 0
        assert item["is_container"] is True
        assert item["coins_min_cp"] == bag.coins_min_cp
        assert item["coins_max_cp"] == bag.coins_max_cp
        assert item["coins_round_cp"] == bag.coins_round_cp

    rows = level_rows(club)
    assert rows["Test Template"][2] == 0
    assert rows["Test Template"][4] == 0
    assert rows["Test Template"][5] == 0
    assert rows["Test Template"][10] == 0
    assert rows["Test Template"][11] == 0
    assert rows["Test Template"][16] == 0
    assert rows["Test Template"][17] == 0
    assert rows["Test Template"][20] == 0


def test_present_bag_left_as_is(club, template):
    """An existing bag item is left as is; no duplicate is created."""
    old_level_row(template, 3, "Coin Bag (Levels 2-4)")
    existing = Item.objects.create(
        club=club,
        name="Coin Bag (Levels 2-4)",
        value_cp=0,
        is_container=True,
        coins_min_cp=10_000,
        coins_max_cp=25_000,
        coins_round_cp=None,
    )

    out = run(club, apply=True)

    items = Item.objects.filter(club=club, name="Coin Bag (Levels 2-4)")
    assert items.count() == 1
    assert items.first().id == existing.id
    assert '"Coin Bag (Levels 2-4)": present, leaving as is' in out


def test_edited_rows_left_alone(club, template):
    """Rows with non-seeded values are listed with template, level, value, unchanged."""
    old_level_row(template, 3, "Coin Bag (Levels 2-4)")
    row = StartingEquipmentLevelCoins.objects.create(template=template, level=7, coins_cp=12345)

    out = run(club, apply=True)

    row.refresh_from_db()
    assert row.coins_cp == 12345
    assert row.coin_bag_id is None
    assert "12345 cp != 50000 cp old seeded value, leaving" in out


def test_row_with_bag_skipped(club, template):
    """A row that already has a bag is skipped, coins untouched."""
    old_level_row(template, 3, "Coin Bag (Levels 2-4)")
    bag_item = Item.objects.create(
        club=club,
        name="Coin Bag (Levels 2-4)",
        value_cp=0,
        is_container=True,
        coins_min_cp=10_000,
        coins_max_cp=25_000,
        coins_round_cp=None,
    )
    StartingEquipmentLevelCoins.objects.create(
        template=template,
        level=4,
        coins_cp=25_000,
        coin_bag=bag_item,
    )

    out = run(club, apply=True)

    row = StartingEquipmentLevelCoins.objects.get(template=template, level=4)
    assert row.coins_cp == 25_000
    assert row.coin_bag_id == bag_item.id
    assert "already has bag" in out


def test_row_with_bag_and_old_value_skipped(club, template):
    """A row with a bag and coins matching the old value is skipped."""
    bag_item = Item.objects.create(
        club=club,
        name="Coin Bag (Levels 2-4)",
        value_cp=0,
        is_container=True,
        coins_min_cp=10_000,
        coins_max_cp=25_000,
        coins_round_cp=None,
    )
    StartingEquipmentLevelCoins.objects.create(
        template=template,
        level=3,
        coins_cp=25_000,
        coin_bag=bag_item,
    )

    out = run(club, apply=True)

    assert "already has bag" in out


def test_second_apply_changes_nothing(club, template):
    """A second apply run creates nothing and converts nothing."""
    old_level_row(template, 3, "Coin Bag (Levels 2-4)")

    out = run(club, apply=True)
    before_items = bag_items(club)
    before_rows = level_rows(club)
    out = run(club, apply=True)

    assert bag_items(club) == before_items
    assert level_rows(club) == before_rows
    assert "Bags created: 0" in out
    assert "Rows converted: 0" in out


def test_club_leaves_other_club_alone(club, other_club, template):
    """--club on one club does not touch another club's rows or items."""
    other_template = StartingEquipmentTemplate.objects.create(
        club=other_club, name="Other Template", is_active=True
    )
    old_level_row(template, 3, "Coin Bag (Levels 2-4)")
    old_level_row(other_template, 3, "Coin Bag (Levels 2-4)")

    run(club, apply=True)

    assert Item.objects.filter(club=other_club, name__in=[b.name for b in COIN_BAGS]).count() == 0
    row = StartingEquipmentLevelCoins.objects.get(template=other_template, level=3)
    assert row.coins_cp == OLD_SEEDED_COINS_CP["Coin Bag (Levels 2-4)"]
    assert row.coin_bag_id is None


def test_all_converts_both_clubs(club, other_club, template):
    """--all converts every club."""
    other_template = StartingEquipmentTemplate.objects.create(
        club=other_club, name="Other Template", is_active=True
    )
    old_level_row(template, 3, "Coin Bag (Levels 2-4)")
    old_level_row(other_template, 3, "Coin Bag (Levels 2-4)")

    out = run(club, apply=True, all_clubs=True)

    assert Item.objects.filter(club=club, name="Coin Bag (Levels 2-4)").count() == 1
    assert Item.objects.filter(club=other_club, name="Coin Bag (Levels 2-4)").count() == 1
    assert "All clubs done" in out


def test_retired_bag_name_skipped(club, template):
    """A retired bag item: its band rows are left and listed, no new item created."""
    old_level_row(template, 3, "Coin Bag (Levels 2-4)")
    Item.objects.create(
        club=club,
        name="Coin Bag (Levels 2-4)",
        value_cp=0,
        is_container=True,
        retired=True,
        coins_min_cp=10_000,
        coins_max_cp=25_000,
        coins_round_cp=None,
    )

    out = run(club, apply=True)

    items = Item.objects.filter(club=club, name="Coin Bag (Levels 2-4)")
    assert items.count() == 1
    assert items.first().retired is True
    row = StartingEquipmentLevelCoins.objects.get(template=template, level=3)
    assert row.coins_cp == 25_000
    assert row.coin_bag_id is None
    assert "retired, skipping" in out


def test_ambiguous_bag_name_skipped(club, template):
    """Two items with the same bag name: skipped and listed, rows left."""
    old_level_row(template, 3, "Coin Bag (Levels 2-4)")
    Item.objects.create(
        club=club,
        name="Coin Bag (Levels 2-4)",
        value_cp=0,
        is_container=True,
        coins_min_cp=10_000,
        coins_max_cp=25_000,
        coins_round_cp=None,
    )
    Item.objects.create(
        club=club,
        name="Coin Bag (Levels 2-4)",
        value_cp=0,
        is_container=True,
        coins_min_cp=10_000,
        coins_max_cp=25_000,
        coins_round_cp=None,
    )

    out = run(club, apply=True)

    items = Item.objects.filter(club=club, name="Coin Bag (Levels 2-4)")
    assert items.count() == 2
    row = StartingEquipmentLevelCoins.objects.get(template=template, level=3)
    assert row.coins_cp == 25_000
    assert row.coin_bag_id is None
    assert "items share this name, skipping" in out


def test_unknown_slug_raises(club):
    """An unknown club slug raises CommandError."""
    with pytest.raises(CommandError):
        call_command("seed_coin_bags", "--club", "no-such-club", stdout=StringIO())


def test_no_clubs_prints_message():
    """--all with no clubs prints a message and returns."""
    Club.objects.all().delete()
    out = StringIO()
    call_command("seed_coin_bags", "--all", stdout=out)
    assert "No clubs found." in out.getvalue()


def test_missing_level_rows_not_created(club, template):
    """A template with only level 3 still has only one row after the command."""
    old_level_row(template, 3, "Coin Bag (Levels 2-4)")

    run(club, apply=True)

    count = StartingEquipmentLevelCoins.objects.filter(template=template).count()
    assert count == 1


def test_inactive_template_rows_converted(club):
    """Inactive templates are converted too."""
    inactive = StartingEquipmentTemplate.objects.create(
        club=club, name="Inactive Template", is_active=False
    )
    old_level_row(inactive, 3, "Coin Bag (Levels 2-4)")

    run(club, apply=True)

    row = StartingEquipmentLevelCoins.objects.get(template=inactive, level=3)
    assert row.coins_cp == 0
    assert row.coin_bag_id is not None


def test_club_and_all_required(club):
    """Neither --club nor --all is an error."""
    with pytest.raises(CommandError):
        call_command("seed_coin_bags", stdout=StringIO())


def test_club_and_all_mutually_exclusive(club):
    """--club and --all together is an error."""
    with pytest.raises(CommandError):
        call_command("seed_coin_bags", "--club", club.slug, "--all", stdout=StringIO())

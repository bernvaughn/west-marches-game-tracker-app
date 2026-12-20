"""Exercise weapon columns on items created by the previous schema."""

import os
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import pytest

SCRIPT = dedent(
    """
    import django

    django.setup()

    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    before = [("items", "0027_mark_srd_items")]
    after = [("items", "0028_item_weapon_fields")]
    defaults = dict(
        weapon_category="", damage_dice="", damage_type="", versatile_dice="",
        weapon_properties="", range_normal_ft=None, range_long_ft=None, mastery="",
    )

    def migrate(target):
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    apps = migrate(before)
    club = apps.get_model("accounts", "Club").objects.create(name="Old Club", slug="old")
    old_item = apps.get_model("items", "Item")
    enchantment = apps.get_model("items", "Enchantment").objects.create(
        club=club, name_pattern="{base} +1"
    )
    sword = old_item.objects.create(club=club, name="Longsword", value_cp=1500, is_srd=True)
    old_item.objects.create(club=club, name="Leather Armor", armor_base_ac=11, armor_dex="full")
    old_item.objects.create(
        club=club, name="Longsword +1", base_item=sword, enchantment=enchantment, value_cp=60000
    )
    old_item.objects.create(club=club, name="Retired Sword", retired=True)
    expected = list(old_item.objects.order_by("pk").values())

    def check_upgraded(item):
        assert list(item.objects.order_by("pk").values()) == [
            {**row, **defaults} for row in expected
        ]
        constraints = {constraint.name: constraint for constraint in item._meta.constraints}
        for row in item.objects.all():
            for name in ("item_weapon_needs_category", "item_weapon_range_pair"):
                constraints[name].validate(item, row)

    item = migrate(after).get_model("items", "Item")
    check_upgraded(item)

    # A worker on the previous release still inserts using the old column list.
    old_item.objects.create(club=club, name="Old worker item")
    expected = list(old_item.objects.order_by("pk").values())
    check_upgraded(item)

    old_item = migrate(before).get_model("items", "Item")
    assert list(old_item.objects.order_by("pk").values()) == expected

    check_upgraded(migrate(after).get_model("items", "Item"))
    """
)


@pytest.mark.story("U835")
def test_weapon_fields_migrate_and_reverse_on_existing_rows(tmp_path):
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=Path(__file__).resolve().parents[2],
        env={
            **os.environ,
            "DJANGO_SETTINGS_MODULE": "config.settings",
            "DJANGO_DEBUG": "1",
            "DATABASE_PATH": str(tmp_path / "db.sqlite3"),
        },
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr

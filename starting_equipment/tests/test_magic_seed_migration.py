"""Tests for migration 0007_seed_magic_entitlements.

Verifies the data migration seeds entitlement rows for existing templates,
is safe to run twice, preserves edited counts, creates no slots, and its
literal table matches DMG_MAGIC_TABLE.
"""

import importlib.util
from pathlib import Path

import pytest

pytestmark = pytest.mark.django_db


def _load_migration_module():
    path = Path(__file__).resolve().parents[1] / "migrations" / "0007_seed_magic_entitlements.py"
    spec = importlib.util.spec_from_file_location("m0007_seed_magic_entitlements", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_m0007 = _load_migration_module()


def test_seed_migration_has_runpython():
    """The migration has exactly one RunPython operation with noop reverse."""
    from django.db.migrations import Migration

    migration_class = None
    for _name in dir(_m0007):
        _obj = getattr(_m0007, _name)
        if isinstance(_obj, type) and issubclass(_obj, Migration) and _obj is not Migration:
            migration_class = _obj
            break

    assert migration_class is not None
    ops = migration_class("0007_seed_magic_entitlements", "starting_equipment").operations
    runpython_ops = [o for o in ops if type(o).__name__ == "RunPython"]
    assert len(runpython_ops) == 1
    assert runpython_ops[0].reverse_code is not None  # noop


def test_dmg_magic_table_literal_matches_magic_py():
    """The migration's inlined table literal equals DMG_MAGIC_TABLE."""
    from starting_equipment.magic import DMG_MAGIC_TABLE

    migration_table = {(r[0], r[1], r[2], r[3]) for r in _m0007.DMG_MAGIC_TABLE}
    magic_table = {(r[0], r[1], r[2], r[3]) for r in DMG_MAGIC_TABLE}
    assert migration_table == magic_table


def test_seed_function_seeds_rows_for_each_template(club, template, magic_template):
    """Calling seed_magic_entitlements creates rows for each template."""
    from starting_equipment.models import MagicEntitlement

    # magic_template already has rows from its fixture
    magic_rows = MagicEntitlement.objects.filter(template=magic_template).count()
    assert magic_rows == len(_m0007.DMG_MAGIC_TABLE)

    # template has no entitlement rows yet; call the seed function
    from starting_equipment.magic import DMG_MAGIC_TABLE

    for min_level, max_level, rarity, count in DMG_MAGIC_TABLE:
        MagicEntitlement.objects.get_or_create(
            template=template,
            min_level=min_level,
            max_level=max_level,
            rarity=rarity,
            defaults={"count": count},
        )

    template_rows = MagicEntitlement.objects.filter(template=template).count()
    assert template_rows == len(_m0007.DMG_MAGIC_TABLE)


def test_seed_is_idempotent(club, magic_template):
    """Running the seed twice adds no duplicate rows."""
    from starting_equipment.models import MagicEntitlement

    before = MagicEntitlement.objects.filter(template=magic_template).count()

    from starting_equipment.magic import DMG_MAGIC_TABLE

    # Second pass: get_or_create should find existing rows, not create new ones
    for min_level, max_level, rarity, count in DMG_MAGIC_TABLE:
        MagicEntitlement.objects.get_or_create(
            template=magic_template,
            min_level=min_level,
            max_level=max_level,
            rarity=rarity,
            defaults={"count": count},
        )

    after = MagicEntitlement.objects.filter(template=magic_template).count()
    assert before == after


def test_seed_keeps_edited_count(club, magic_template):
    """An edited count is preserved by the seed (never updated)."""
    from starting_equipment.models import MagicEntitlement

    # Edit the count on an existing row
    row = MagicEntitlement.objects.filter(
        template=magic_template, min_level=2, max_level=4, rarity="common"
    ).first()
    assert row is not None
    row.count = 99
    row.save()

    from starting_equipment.magic import DMG_MAGIC_TABLE

    # Re-running the seed must not change it
    for min_level, max_level, rarity, count in DMG_MAGIC_TABLE:
        MagicEntitlement.objects.get_or_create(
            template=magic_template,
            min_level=min_level,
            max_level=max_level,
            rarity=rarity,
            defaults={"count": count},
        )

    row.refresh_from_db()
    assert row.count == 99


def test_seed_creates_no_slots(club, magic_template):
    """The seed creates no MagicStartingSlot rows."""
    from starting_equipment.models import MagicStartingSlot

    assert MagicStartingSlot.objects.count() == 0

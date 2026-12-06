"""Data migration to seed MagicEntitlement rows from DMG_MAGIC_TABLE for existing templates."""

from django.db import migrations


# DMG 2024 Magic Item Table: (min_level, max_level, rarity, count)
# Inlined here so the migration stays frozen and does not depend on starting_equipment.magic
DMG_MAGIC_TABLE = (
    (2, 4, "common", 1),
    (5, 10, "common", 1),
    (5, 10, "uncommon", 1),
    (11, 16, "common", 2),
    (11, 16, "uncommon", 3),
    (11, 16, "rare", 1),
    (17, 20, "common", 2),
    (17, 20, "uncommon", 4),
    (17, 20, "rare", 3),
    (17, 20, "very_rare", 1),
)


def seed_magic_entitlements(apps, schema_editor):
    """Create MagicEntitlement rows for each existing template using the DMG table.

    Uses get_or_create so running twice adds no duplicate rows.
    Never updates existing rows (preserves admin edits).
    Creates no slots and runs no backfill.
    """
    StartingEquipmentTemplate = apps.get_model("starting_equipment", "StartingEquipmentTemplate")
    MagicEntitlement = apps.get_model("starting_equipment", "MagicEntitlement")

    for template in StartingEquipmentTemplate.objects.all():
        for min_level, max_level, rarity, count in DMG_MAGIC_TABLE:
            MagicEntitlement.objects.get_or_create(
                template=template,
                min_level=min_level,
                max_level=max_level,
                rarity=rarity,
                defaults={"count": count},
            )


class Migration(migrations.Migration):

    dependencies = [
        ("starting_equipment", "0006_magic_models"),
    ]

    operations = [
        migrations.RunPython(seed_magic_entitlements, reverse_code=migrations.RunPython.noop),
    ]

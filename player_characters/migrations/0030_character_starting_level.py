from django.db import migrations, models


def _allowance(entitlements, level):
    allowance = {}
    if level is None or level < 2:
        return allowance
    for row in entitlements:
        if row.min_level <= level <= row.max_level:
            allowance[row.rarity] = allowance.get(row.rarity, 0) + row.count
    return allowance


def fill_starting_level(apps, schema_editor):
    Character = apps.get_model("player_characters", "Character")
    Change = apps.get_model("player_characters", "CharacterLevelChange")
    Template = apps.get_model("starting_equipment", "StartingEquipmentTemplate")
    Entitlement = apps.get_model("starting_equipment", "MagicEntitlement")
    Slot = apps.get_model("starting_equipment", "MagicStartingSlot")
    seen = set()
    changes = Change.objects.filter(kind="level_up").order_by("character_id", "at", "id")
    for change in changes.iterator():
        if change.character_id in seen:
            continue
        seen.add(change.character_id)
        if change.total_before is None:
            continue
        character = Character.objects.get(pk=change.character_id)
        character.starting_level = change.total_before
        character.save(update_fields=["starting_level"])
        template = Template.objects.filter(club_id=character.club_id, is_active=True).first()
        rows = list(Entitlement.objects.filter(template=template)) if template else []
        allowance = _allowance(rows, change.total_before)
        open_slots = Slot.objects.filter(
            character_id=character.pk, state="open", item__isnull=True, request__isnull=True
        )
        for slot in open_slots:
            if slot.position > allowance.get(slot.rarity, 0):
                slot.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("player_characters", "0029_character_size"),
        ("starting_equipment", "0011_line_choice_option_coins"),
    ]

    operations = [
        migrations.AddField(
            model_name="character",
            name="starting_level",
            field=models.PositiveSmallIntegerField(
                blank=True,
                help_text="Level when the character was made. Set at the first level-up in play.",
                null=True,
            ),
        ),
        migrations.RunPython(fill_starting_level, migrations.RunPython.noop),
    ]

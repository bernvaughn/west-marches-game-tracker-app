from django.db import migrations, models


KEY_MAP = {
    "orc_barbarian": "orc_1",
    "halfling_bard": "halfling_1",
    "human_cleric": "human_1",
    "elf_druid": "elf_1",
    "dwarf_fighter": "dwarf_1",
    "human_monk": "human_2",
    "dragonborn_paladin": "dragonborn_1",
    "elf_ranger": "elf_2",
    "halfling_rogue": "halfling_2",
    "tiefling_sorcerer": "tiefling_1",
    "tiefling_warlock": "tiefling_2",
    "gnome_wizard": "gnome_1",
    "goliath_fighter": "goliath_1",
    "gnome_rogue": "gnome_2",
    "dwarf_cleric": "dwarf_2",
    "human_wizard": "human_3",
}


def rename_portraits(apps, schema_editor, mapping):
    characters = apps.get_model("player_characters", "Character")
    portraits = characters.objects.using(schema_editor.connection.alias)
    for old_key, new_key in mapping.items():
        portraits.filter(portrait=old_key).update(portrait=new_key)


def forwards(apps, schema_editor):
    rename_portraits(apps, schema_editor, KEY_MAP)


def backwards(apps, schema_editor):
    rename_portraits(apps, schema_editor, {new: old for old, new in KEY_MAP.items()})


class Migration(migrations.Migration):
    dependencies = [("player_characters", "0026_character_ability_method")]

    operations = [
        migrations.AlterField(
            model_name="character",
            name="portrait",
            field=models.CharField("Portrait", max_length=32, blank=True, default="", db_default=""),
        ),
        migrations.RunPython(forwards, backwards),
    ]

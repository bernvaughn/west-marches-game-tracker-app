from django.db import migrations, models
from django.db.models.functions import Lower

# Names in SRD 5.1 or SRD 5.2.1. Literals: a migration must not follow later edits to defaults.
SRD_NAMES = {
    "CharacterClass": [
        "Barbarian", "Bard", "Cleric", "Druid", "Fighter", "Monk",
        "Paladin", "Ranger", "Rogue", "Sorcerer", "Warlock", "Wizard",
    ],
    "Species": [
        "Dragonborn", "Dwarf", "Elf", "Gnome", "Goliath", "Half-Elf",
        "Half-Orc", "Halfling", "Human", "Orc", "Tiefling",
    ],
    "Background": ["Acolyte", "Criminal", "Sage", "Soldier"],
}  # fmt: skip


def mark_srd(apps, schema_editor):
    for model_name, names in SRD_NAMES.items():
        model = apps.get_model("character_options", model_name)
        model.objects.annotate(lname=Lower("name")).filter(
            lname__in=[n.lower() for n in names]
        ).update(is_srd=True)


class Migration(migrations.Migration):
    dependencies = [
        ("character_options", "0010_effects"),
    ]

    operations = [
        migrations.AddField(
            model_name=model_name,
            name="is_srd",
            field=models.BooleanField(default=False, db_default=False),
        )
        for model_name in ("species", "characterclass", "background")
    ] + [migrations.RunPython(mark_srd, migrations.RunPython.noop)]

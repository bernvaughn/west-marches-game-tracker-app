from character_options.species_editions import restore_species_editions, retag_species_editions
from django.db import migrations


def forward(apps, schema_editor):
    retag_species_editions(
        apps.get_model("character_options", "Species"),
        apps.get_model("character_options", "OptionFeature"),
    )


def backward(apps, schema_editor):
    restore_species_editions(
        apps.get_model("character_options", "Species"),
        apps.get_model("character_options", "OptionFeature"),
    )


class Migration(migrations.Migration):

    dependencies = [
        ("character_options", "0007_remove_srd_subclass_sentence"),
    ]

    operations = [
        migrations.RunPython(forward, backward),
    ]

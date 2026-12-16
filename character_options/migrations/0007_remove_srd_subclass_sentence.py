from character_options.subclass_text import (
    remove_srd_subclass_sentence,
    restore_srd_subclass_sentence,
)
from django.db import migrations


def forward(apps, schema_editor):
    remove_srd_subclass_sentence(apps.get_model("character_options", "OptionFeature"))


def backward(apps, schema_editor):
    restore_srd_subclass_sentence(apps.get_model("character_options", "OptionFeature"))


class Migration(migrations.Migration):

    dependencies = [
        ("character_options", "0006_optionfeature_uses_recharge_level_table"),
    ]

    operations = [
        migrations.RunPython(forward, backward),
    ]

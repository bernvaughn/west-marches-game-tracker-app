import sys

from django.db import migrations

from items.trait_conversion import convert_traits


def convert(apps, schema_editor):
    convert_traits(
        apps.get_model("items", "Item"),
        apps.get_model("items", "Enchantment"),
        apps.get_model("items", "ItemTag"),
        sys.stdout.write,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("items", "0020_traits_to_tags"),
    ]

    operations = [
        migrations.RunPython(convert, migrations.RunPython.noop),
        migrations.RemoveField(model_name="item", name="traits"),
        migrations.RemoveField(model_name="enchantment", name="traits"),
    ]

from django.db import migrations, models

from character_options.class_roles import mark_first_class_traits_in


def mark_first_class_traits(apps, schema_editor):
    mark_first_class_traits_in(apps.get_model("character_options", "OptionFeature"))


class Migration(migrations.Migration):

    dependencies = [
        ("character_options", "0003_subclass_feat_optionfeature_featureoption"),
    ]

    operations = [
        migrations.AddField(
            model_name="optionfeature",
            name="class_role",
            field=models.CharField(
                choices=[
                    ("any", "Any class level"),
                    ("first", "First class only"),
                    ("added", "Added class only"),
                ],
                default="any",
                max_length=10,
            ),
        ),
        migrations.RunPython(mark_first_class_traits, migrations.RunPython.noop),
    ]

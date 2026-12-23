"""Add choice_option and coins_cp to both starting equipment line models."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("starting_equipment", "0010_gold_option"),
    ]

    operations = [
        migrations.AddField(
            model_name="startingequipmentclassline",
            name="choice_option",
            field=models.CharField(
                max_length=50,
                blank=True,
                default="",
                db_default="",
            ),
        ),
        migrations.AddField(
            model_name="startingequipmentclassline",
            name="coins_cp",
            field=models.PositiveIntegerField(
                default=0,
                db_default=0,
            ),
        ),
        migrations.AddField(
            model_name="startingequipmentbackgroundline",
            name="choice_option",
            field=models.CharField(
                max_length=50,
                blank=True,
                default="",
                db_default="",
            ),
        ),
        migrations.AddField(
            model_name="startingequipmentbackgroundline",
            name="coins_cp",
            field=models.PositiveIntegerField(
                default=0,
                db_default=0,
            ),
        ),
    ]

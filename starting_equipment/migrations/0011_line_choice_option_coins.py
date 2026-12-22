"""Add choice_option and coins_cp fields to StartingEquipmentClassLine and StartingEquipmentBackgroundLine.

This migration adds two new fields to the line models:
- `choice_option`: a CharField for grouping lines into options.
- `coins_cp`: a PositiveIntegerField for the line's coin value.

Both fields have db_default values so that existing rows are not left with NULL
values.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("starting_equipment", "0010_gold_option"),
    ]

    operations = [
        # Add choice_option field to StartingEquipmentClassLine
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
        # Add coins_cp field to StartingEquipmentClassLine
        migrations.AddField(
            model_name="startingequipmentclassline",
            name="coins_cp",
            field=models.PositiveIntegerField(
                default=0,
                db_default=0,
            ),
        ),
        # Add choice_option field to StartingEquipmentBackgroundLine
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
        # Add coins_cp field to StartingEquipmentBackgroundLine
        migrations.AddField(
            model_name="startingequipmentbackgroundline",
            name="coins_cp",
            field=models.PositiveIntegerField(
                default=0,
                db_default=0,
            ),
        ),
    ]
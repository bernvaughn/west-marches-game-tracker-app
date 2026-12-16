from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("player_characters", "0022_added_classes_and_level_changes"),
    ]

    operations = [
        migrations.AddField(
            model_name="character",
            name="rules_edition",
            field=models.CharField(
                choices=[("2024", "2024 rules (SRD 5.2.1)"), ("2014", "2014 rules (SRD 5.1)")],
                default="2024",
                max_length=4,
                verbose_name="Rules edition",
                blank=True,
            ),
            preserve_default=False,
        ),
        migrations.AlterField(
            model_name="character",
            name="rules_edition",
            field=models.CharField(
                blank=True,
                choices=[("2024", "2024 rules (SRD 5.2.1)"), ("2014", "2014 rules (SRD 5.1)")],
                default="",
                max_length=4,
                verbose_name="Rules edition",
            ),
        ),
    ]

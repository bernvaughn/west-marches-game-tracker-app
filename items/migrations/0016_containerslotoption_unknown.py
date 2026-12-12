from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("items", "0015_previous_migration"),
    ]

    operations = [
        migrations.AddField(
            model_name="containerslotoption",
            name="unknown",
            field=models.BooleanField(default=False),
        ),
    ]
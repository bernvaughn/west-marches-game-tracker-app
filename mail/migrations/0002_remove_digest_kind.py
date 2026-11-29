# Remove the digest email kind and delete any leftover digest preference/notice rows.

from django.db import migrations, models


def delete_digest_rows(apps, schema_editor):
    """Delete any existing digest preference and notice rows so old data cannot break."""
    EmailPreference = apps.get_model("mail", "EmailPreference")
    NoticeSent = apps.get_model("mail", "NoticeSent")
    EmailPreference.objects.filter(kind="digest").delete()
    NoticeSent.objects.filter(kind="digest").delete()


def noop(apps, schema_editor):
    """Reverse is a no-op: we do not restore digest rows."""
    return None


class Migration(migrations.Migration):

    dependencies = [
        ("mail", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(delete_digest_rows, noop),
        migrations.AlterField(
            model_name="emailpreference",
            name="kind",
            field=models.CharField(
                choices=[("reminder", "Reminder"), ("notice", "Notice")],
                max_length=10,
            ),
        ),
        migrations.AlterField(
            model_name="noticesent",
            name="kind",
            field=models.CharField(
                choices=[
                    ("reminder", "Reminder"),
                    ("cancel", "Cancelled"),
                    ("change", "Changed"),
                ],
                max_length=10,
            ),
        ),
    ]

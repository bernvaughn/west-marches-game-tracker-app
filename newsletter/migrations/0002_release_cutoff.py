"""Create the newsletter_reminders_since JobRun row (spec decision 16)."""

from django.db import migrations
from django.utils import timezone


def create_job_run(apps, schema_editor):
    """Stamp the reminder cutoff row at migration time so there is no backfill."""
    JobRun = apps.get_model("mail", "JobRun")
    JobRun.objects.get_or_create(
        name="newsletter_reminders_since",
        defaults={"last_run_at": timezone.now(), "ok": True, "note": ""},
    )


def delete_job_run(apps, schema_editor):
    JobRun = apps.get_model("mail", "JobRun")
    JobRun.objects.filter(name="newsletter_reminders_since").delete()


class Migration(migrations.Migration):

    dependencies = [
        ("newsletter", "0001_initial"),
        ("mail", "0003_newsletter_kinds"),
    ]

    operations = [
        migrations.RunPython(create_job_run, delete_job_run),
    ]

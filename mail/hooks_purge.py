"""Mail job hook: delete archived clubs after 30 days."""

from mail.jobs import register_job


def _purge_job():
    from django.core.management import call_command

    call_command("purge_archived_clubs", apply=True)


def register():
    register_job("purge_archived_clubs", _purge_job)

"""Mail job hook: delete accounts that never confirmed their email after 7 days."""

from mail.jobs import register_job


def _purge_job():
    from django.core.management import call_command

    call_command("purge_unconfirmed_accounts", apply=True)


def register():
    register_job("purge_unconfirmed_accounts", _purge_job)

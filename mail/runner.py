"""One cycle of mail work: send queued email, then run every registered job."""

import logging

from django.core.management import call_command
from django.utils import timezone

from mail.jobs import registered_jobs
from mail.models import JobRun

logger = logging.getLogger(__name__)


def run_mail_cycle(stdout=None, stderr=None):
    """Send queued email, run each registered job and record a JobRun per job."""
    if stdout is not None:
        call_command("send_queued_email", stdout=stdout)
    else:
        call_command("send_queued_email")

    for name, fn in registered_jobs():
        run_at = timezone.now()
        ok = True
        note = ""
        try:
            fn()
        except Exception as e:
            ok = False
            note = f"{type(e).__name__}: {e}"
            logger.error("Job %s failed: %s", name, note)
            if stderr is not None:
                stderr.write(f"Job {name} failed: {note}")

        JobRun.objects.update_or_create(
            name=name,
            defaults={"last_run_at": run_at, "ok": ok, "note": note},
        )

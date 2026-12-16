"""Clear expired and old rows. Run once a day by downtime-cleanup.timer."""

import logging
from datetime import timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from oauth2_provider.models import (
    get_access_token_model,
    get_grant_model,
    get_id_token_model,
    get_refresh_token_model,
)

from core.models import UsedFormToken
from mail.models import EmailMessage, NoticeSent
from player_items.models import PlayerNotice

logger = logging.getLogger(__name__)

FORM_TOKEN_DAYS = 7
NOTICE_DAYS = 90


def _rows_removed(models, fn):
    """Run ``fn`` and return how many rows it removed from ``models``."""
    before = sum(m.objects.count() for m in models)
    fn()
    after = sum(m.objects.count() for m in models)
    return max(0, before - after)


class Command(BaseCommand):
    help = "Clear expired sessions and tokens, and old emails, form tokens and notices."

    def handle(self, *args, **options):
        now = timezone.now()
        from django.contrib.sessions.models import Session

        steps = [
            ("sessions", lambda: _rows_removed([Session], lambda: call_command("clearsessions"))),
            (
                "oauth_tokens",
                lambda: _rows_removed(
                    [
                        get_access_token_model(),
                        get_refresh_token_model(),
                        get_id_token_model(),
                        get_grant_model(),
                    ],
                    lambda: call_command("cleartokens", stdout=self.stdout, stderr=self.stderr),
                ),
            ),
            (
                "emails",
                lambda: _rows_removed(
                    [EmailMessage], lambda: call_command("prune_email", stdout=self.stdout)
                ),
            ),
            (
                "form_tokens",
                lambda: UsedFormToken.objects.filter(
                    created__lt=now - timedelta(days=FORM_TOKEN_DAYS)
                ).delete()[0],
            ),
            (
                "notices_sent",
                lambda: NoticeSent.objects.filter(
                    kind__in=[
                        NoticeSent.Kind.REMINDER,
                        NoticeSent.Kind.CANCEL,
                        NoticeSent.Kind.CHANGE,
                    ],
                    created__lt=now - timedelta(days=NOTICE_DAYS),
                ).delete()[0],
            ),
            (
                "player_notices",
                lambda: PlayerNotice.objects.filter(
                    dismissed_at__lt=now - timedelta(days=NOTICE_DAYS)
                ).delete()[0],
            ),
        ]

        failed = []
        for name, step in steps:
            try:
                count = step()
            except Exception as exc:
                logger.exception("Cleanup step %s failed", name)
                self.stderr.write(f"{name}: FAILED {type(exc).__name__}: {exc}")
                failed.append(name)
                continue
            logger.info("Cleanup step %s deleted %s", name, count)
            self.stdout.write(f"{name}: deleted {count}")

        if failed:
            raise CommandError(f"{len(failed)} cleanup step(s) failed: {', '.join(failed)}")

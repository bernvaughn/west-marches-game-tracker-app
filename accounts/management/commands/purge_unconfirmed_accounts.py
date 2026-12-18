"""Delete accounts that never confirmed their email after 7 days. Dry run unless --apply."""

import logging
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Exists, OuterRef, ProtectedError, RestrictedError
from django.utils import timezone

from accounts.models import Membership, User

UNCONFIRMED_DAYS = 7

logger = logging.getLogger("accounts")


class Command(BaseCommand):
    help = "Delete accounts unconfirmed for over 7 days with no membership. Dry run unless --apply."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Delete the accounts.")

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(days=UNCONFIRMED_DAYS)
        due = list(
            User.objects.filter(
                email_unconfirmed_since__isnull=False,
                email_unconfirmed_since__lt=cutoff,
                is_staff=False,
                is_superuser=False,
            )
            .filter(~Exists(Membership.objects.filter(user=OuterRef("pk"))))
            .order_by("pk")
        )
        if not due:
            self.stdout.write("No unconfirmed accounts are due.")
            return
        done = 0
        for user in due:
            if not options["apply"]:
                self.stdout.write(f"Would delete {user.email}")
                continue
            email = user.email
            try:
                user.delete()
            except (ProtectedError, RestrictedError) as exc:
                self.stderr.write(f"Skipped {email}: {exc}")
                logger.warning("Skipped purge of unconfirmed account %s: %s", email, exc)
                continue
            logger.warning("Deleted unconfirmed account %s", email)
            self.stdout.write(f"Deleted unconfirmed account {email}")
            done += 1
        if options["apply"]:
            self.stdout.write(f"Deleted {done} of {len(due)} unconfirmed accounts.")
        else:
            self.stdout.write(
                f"{len(due)} unconfirmed accounts are due. Run with --apply to delete them."
            )

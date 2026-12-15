"""Delete clubs that were archived 30 or more days ago. Dry run unless --apply."""

import logging
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import Club
from config import plans
from core.club_purge import PurgeRefused, club_counts, purge_club

logger = logging.getLogger("accounts")


def _describe(club, counts):
    owner = club.owner.email if club.owner_id and club.owner.email else "no owner"
    parts = [f"{k}={v}" for k, v in sorted(counts.deleted.items())]
    parts += [f"{k}=nulled {v}" for k, v in sorted(counts.nulled.items())]
    return f"{club.name} ({club.slug}), owner {owner}, {counts.total} rows: " + ", ".join(parts)


class Command(BaseCommand):
    help = "Delete clubs archived for ARCHIVE_DAYS or more. Dry run unless --apply."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Delete the clubs.")

    def handle(self, *args, **options):
        now = timezone.now()
        cutoff = now - timedelta(days=plans.ARCHIVE_DAYS)
        due = list(
            Club.objects.filter(
                archived_at__isnull=False,
                archived_at__lte=cutoff,
                demo_sandbox__isnull=True,
            )
            .select_related("owner")
            .order_by("pk")
        )
        if not due:
            self.stdout.write("No archived clubs are due.")
            return
        done = 0
        for club in due:
            if not options["apply"]:
                self.stdout.write("Would delete " + _describe(club, club_counts(club)))
                continue
            try:
                counts = purge_club(club, now=now)
            except PurgeRefused as exc:
                self.stderr.write(f"Skipped {club.slug}: {exc}")
                logger.warning("Skipped purge of club %s: %s", club.slug, exc)
                continue
            line = "Deleted " + _describe(club, counts)
            logger.warning(line)
            self.stdout.write(line)
            done += 1
        if options["apply"]:
            self.stdout.write(f"Deleted {done} of {len(due)} due clubs.")
        else:
            self.stdout.write(f"{len(due)} clubs are due. Run with --apply to delete them.")

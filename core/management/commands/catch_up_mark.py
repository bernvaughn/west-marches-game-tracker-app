from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import KEYS, missing_for, record_key


class Command(BaseCommand):
    help = "Record by hand that a club has had a catch-up entry. Dry run unless --apply."

    def add_arguments(self, parser):
        parser.add_argument("key", help="The catch-up key to record.")
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--club", help="Club slug.")
        group.add_argument("--all", action="store_true", help="Every club except demo clubs.")
        parser.add_argument("--apply", action="store_true", help="Write the records.")

    def handle(self, *args, **options):
        key = options["key"]
        if key not in KEYS:
            raise CommandError(f"Unknown key {key!r}. Valid keys: {', '.join(KEYS)}")
        clubs = Club.objects.filter(demo_sandbox__isnull=True).order_by("slug")
        if options["club"]:
            clubs = clubs.filter(slug=options["club"])
            if not clubs.exists():
                raise CommandError(f"No club with slug {options['club']}.")
        targets = [c for c in clubs if any(e.key == key for e in missing_for(c))]
        if not targets:
            self.stdout.write(f"No clubs need {key}.")
            return
        for club in targets:
            self.stdout.write(club.slug)
        if not options["apply"]:
            self.stdout.write(
                f"Dry run. {len(targets)} clubs would be marked {key}. Run again with --apply."
            )
            return
        with transaction.atomic():
            for club in targets:
                record_key(club, key, source="manual")
        self.stdout.write(f"Marked {key} on {len(targets)} clubs.")

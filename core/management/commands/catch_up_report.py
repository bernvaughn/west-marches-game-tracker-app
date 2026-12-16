from django.core.management.base import BaseCommand

from accounts.models import Club
from core.catch_up import missing_for, run_command


class Command(BaseCommand):
    help = "Print the catch-up commands each club still needs. Writes nothing."

    def add_arguments(self, parser):
        parser.add_argument("--club", help="Report on one club (slug).")

    def handle(self, *args, **options):
        slug = options["club"]
        clubs = Club.objects.filter(demo_sandbox__isnull=True)
        if slug:
            if not Club.objects.filter(slug=slug).exists():
                self.stderr.write(f"No club with slug {slug}.")
                return
            if not clubs.filter(slug=slug).exists():
                self.stdout.write(f"{slug} is a demo sandbox club. Skipped.")
                return
            clubs = clubs.filter(slug=slug)
        clubs = clubs.select_related("owner").prefetch_related("catch_ups").order_by("slug")

        any_missing = False
        for club in clubs:
            keys = {row.key for row in club.catch_ups.all()}
            missing = missing_for(club, keys)
            if not missing:
                continue
            any_missing = True
            self.stdout.write(club.slug)
            for entry in missing:
                self.stdout.write(f"  {entry.label}: {run_command(entry, club)}")
        if not any_missing:
            self.stdout.write("All clubs are up to date.")

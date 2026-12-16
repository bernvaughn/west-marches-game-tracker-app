"""Management command to seed the General Store for an existing club."""

from django.core.management import BaseCommand, CommandError
from django.db import transaction

from accounts.features import feature_enabled
from accounts.models import Club
from core.catch_up import record_catch_up
from shops.seeding import seed_default_general_store


class Command(BaseCommand):
    help = "Seed the default General Store (Mabel Packwell) for a club. Idempotent."

    def add_arguments(self, parser):
        parser.add_argument("--club", required=True, help="Club slug")

    def handle(self, *args, **options):
        slug = options["club"]
        try:
            club = Club.objects.get(slug=slug)
        except Club.DoesNotExist as err:
            raise CommandError(f"Club '{slug}' does not exist") from err

        if not feature_enabled(club, "shops"):
            self.stdout.write("Shops are off for this club; skipped")
            return

        with transaction.atomic():
            summary = seed_default_general_store(club)
            record_catch_up(club, "seed_general_store")

        if summary.skipped:
            self.stdout.write("General Store already exists, nothing changed")
        else:
            self.stdout.write(
                f"Created General Store with {summary.items_created} new items "
                f"and {summary.stock_created} stock rows"
            )

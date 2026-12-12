"""Catch-up command: seed example enchantments for clubs.

Dry run by default: the whole run executes inside one transaction and is
rolled back unless ``--apply`` is given, so a dry run shows exactly what an
apply would do without writing anything. Running it twice changes nothing.

Use ``--club <slug>`` to seed one club or ``--all`` to seed every club.
Exactly one of them is required.

Per club it:
1. Calls ``seed_club_enchantments`` to create missing enchantments and tags.
2. Prints each change, then counts.

It never removes or renames an admin's enchantment or tag.

Safe to run once per existing club per deploy (dry run first, then
``--apply``). Idempotent: a second apply run creates nothing.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from items.enchantment_seed import seed_club_enchantments


class Command(BaseCommand):
    help = (
        "Seed example enchantments for clubs. "
        "Dry run by default; use --apply to write. Never removes or renames an admin's enchantment."
    )

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--club", type=str, help="Club slug to seed.")
        group.add_argument(
            "--all",
            action="store_true",
            help="Seed every club.",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Apply changes (default is a dry run that rolls everything back).",
        )

    def handle(self, club=None, apply=False, all=False, *args, **options):
        target_all = all
        club_slug = club

        if target_all:
            clubs = Club.objects.order_by("slug")
            if not clubs:
                self.stdout.write("No clubs found.")
                return
        else:
            if club_slug is None:
                raise CommandError("Club slug required when not using --all.")
            try:
                clubs = [Club.objects.get(slug=club_slug)]
            except Club.DoesNotExist as err:
                raise CommandError(f"Club with slug '{club_slug}' does not exist.") from err

        total_created = total_already = 0
        for club in clubs:
            self.stdout.write(f"Seeding enchantments for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))

            created = already = 0
            with transaction.atomic():
                result = seed_club_enchantments(club)

                created = len(result.enchantments_created)
                already = len(result.already_present)

                if result.enchantments_created:
                    self.stdout.write(f"  Enchantments created: {', '.join(result.enchantments_created)}")

                for name in result.enchantments_created:
                    self.stdout.write(f"  Enchantment created: {name}")

                for name in result.already_present:
                    self.stdout.write(f"  Enchantment already present: {name}")

            if not apply:
                transaction.set_rollback(True)
                self.stdout.write(self.style.WARNING("Dry run complete - rolled back"))

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))
        self.stdout.write(f"  Enchantments created: {total_created}")
        self.stdout.write(f"  Enchantments already present: {total_already}")

        if target_all:
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("All clubs done."))
            self.stdout.write(f"  Enchantments created: {total_created}")
            self.stdout.write(f"  Enchantments already present: {total_already}")
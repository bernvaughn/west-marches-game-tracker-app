"""Catch-up command: seed example enchantments for clubs.

Dry run by default: the whole run executes inside one transaction and is
rolled back unless ``--apply`` is given, so a dry run shows exactly what an
apply would do without writing anything. Running it twice changes nothing.

Use ``--club <slug>`` to seed one club or ``--all`` to seed every club.
Exactly one of them is required.

Per club it calls ``seed_club_enchantments`` to create missing enchantments
and any tags they need, then prints each change and counts. It never removes
or renames an admin's enchantment or tag.

Safe to run once per existing club per deploy (dry run first, then
``--apply``). Idempotent: a second apply run creates nothing.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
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

    def handle(self, *args, **options):
        apply_changes = options["apply"]
        target_all = options["all"]
        club_slug = options["club"]

        if target_all:
            clubs = list(Club.objects.order_by("slug"))
            if not clubs:
                self.stdout.write("No clubs found.")
                return
        else:
            try:
                clubs = [Club.objects.get(slug=club_slug)]
            except Club.DoesNotExist as err:
                raise CommandError(f"Club with slug '{club_slug}' does not exist.") from err

        total_created = total_already = total_tags = 0
        for club in clubs:
            self.stdout.write(f"Seeding enchantments for club '{club.name}' ({club.slug})")
            if not apply_changes:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))

            with transaction.atomic():
                result = seed_club_enchantments(club)

                if result.tags_created:
                    self.stdout.write(f"  Tags created: {', '.join(result.tags_created)}")
                if result.enchantments_created:
                    self.stdout.write(
                        f"  Enchantments created: {', '.join(result.enchantments_created)}"
                    )
                if result.already_present:
                    self.stdout.write(f"  Already present: {', '.join(result.already_present)}")

                if not apply_changes:
                    transaction.set_rollback(True)
                    self.stdout.write(self.style.WARNING("Dry run complete - rolled back"))
                else:
                    record_catch_up(club, "seed_enchantments")

            total_created += len(result.enchantments_created)
            total_already += len(result.already_present)
            total_tags += len(result.tags_created)

            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("Done." if apply_changes else "Dry run done."))
            self.stdout.write(f"  Tags created: {len(result.tags_created)}")
            self.stdout.write(f"  Enchantments created: {len(result.enchantments_created)}")
            self.stdout.write(f"  Already present: {len(result.already_present)}")

        if target_all:
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("All clubs done."))
            self.stdout.write(f"  Tags created: {total_tags}")
            self.stdout.write(f"  Enchantments created: {total_created}")
            self.stdout.write(f"  Already present: {total_already}")

"""Catch-up command: add the default departments to a club's General Store (U373).

Dry run by default: each club runs inside one transaction that is rolled back
unless ``--apply`` is given. A second run changes nothing.

Use ``--club <slug>`` for one club or ``--all`` for every club. Exactly one is
required.

Per club it creates the missing department tags, adds the missing departments
at the end of the General Store's list, and tags the seeded items into them.
It never moves an item that already has a department tag, never renames,
removes or reorders a department, never un-retires a tag, and stops at 12
departments.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from shops.department_seed import seed_general_store_departments


class Command(BaseCommand):
    help = (
        "Add the default General Store departments to a club and tag the seeded items. "
        "Dry run by default; use --apply to write."
    )

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--club", type=str, help="Club slug to update.")
        group.add_argument("--all", action="store_true", help="Update every club.")
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Apply changes (default is a dry run that rolls everything back).",
        )

    def handle(self, *args, **options):
        apply = options["apply"]
        if options["all"]:
            clubs = list(Club.objects.order_by("slug"))
            if not clubs:
                self.stdout.write("No clubs found.")
                return
        else:
            slug = options["club"]
            try:
                clubs = [Club.objects.get(slug=slug)]
            except Club.DoesNotExist as err:
                raise CommandError(f"Club with slug '{slug}' does not exist.") from err

        for club in clubs:
            self.stdout.write(f"Seeding General Store departments for '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))
            with transaction.atomic():
                result = seed_general_store_departments(club)
                if apply and not result.no_shop:
                    record_catch_up(club, "seed_shop_departments")
                if not apply:
                    transaction.set_rollback(True)
            if result.no_shop:
                self.stdout.write("  No General Store, skipped")
                continue
            if result.tags_created:
                self.stdout.write(f"  Tags created: {', '.join(result.tags_created)}")
            for name in result.departments_added:
                self.stdout.write(f"  Department added: {name}")
            for name in result.retired_tags:
                self.stdout.write(f'  "{name}": retired tag, skipping')
            for name in result.no_room:
                self.stdout.write(f'  "{name}": no room (12 departments), skipping')
            for item, tag in result.items_tagged:
                self.stdout.write(f'  "{item}": tagged {tag}')
            for item in result.already_in_department:
                self.stdout.write(f'  "{item}": already in a department, skipping')
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))
            self.stdout.write(f"  Tags created: {len(result.tags_created)}")
            self.stdout.write(f"  Departments added: {len(result.departments_added)}")
            self.stdout.write(f"  Items tagged: {len(result.items_tagged)}")
            self.stdout.write(f"  Already in a department: {len(result.already_in_department)}")

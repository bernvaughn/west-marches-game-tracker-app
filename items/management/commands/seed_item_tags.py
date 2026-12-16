"""Catch-up command: seed SRD item tags and tag SRD items for a club.

Dry run by default: the whole run executes inside one transaction and is
rolled back unless ``--apply`` is given, so a dry run shows exactly what an
apply would do without writing anything. Running it twice changes nothing.

Use ``--club <slug>`` to tag one club or ``--all`` to tag every club.
Exactly one of them is required.

Per club it:
1. Calls ``seed_club_tags`` to create any missing SRD tags.
2. Calls ``tag_srd_items`` to tag the seeded SRD items by exact name.
   - missing: skipped, counted as "not in club"
   - retired: skipped, counted as "retired" (retired items are never touched)
   - more than one active item with that name: skipped, counted as "ambiguous"
   - one active item with tags already: skipped, counted as "already tagged"
   - one active item without tags: tagged, counted as "tagged"
3. Prints each change, then counts.

It never removes or renames an admin's tag.

Safe to run once per existing club per deploy (dry run first, then
``--apply``). Idempotent: a second apply run tags nothing.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from items.srd_tags import tag_srd_items


class Command(BaseCommand):
    help = (
        "Seed SRD item tags and tag SRD items for a club. "
        "Dry run by default; use --apply to write. Never removes or renames an admin tag."
    )

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--club", type=str, help="Club slug to tag.")
        group.add_argument(
            "--all",
            action="store_true",
            help="Tag every club.",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Apply changes (default is a dry run that rolls everything back).",
        )

    def handle(self, *args, **options):
        apply = options["apply"]
        target_all = options["all"]
        club_slug = options["club"]

        if target_all:
            clubs = Club.objects.order_by("slug")
            if not clubs:
                self.stdout.write("No clubs found.")
                return
        else:
            try:
                clubs = [Club.objects.get(slug=club_slug)]
            except Club.DoesNotExist as err:
                raise CommandError(f"Club with slug '{club_slug}' does not exist.") from err

        total_created = total_tagged = total_already = total_missing = total_retired = (
            total_ambiguous
        ) = 0
        for club in clubs:
            self.stdout.write(f"Seeding item tags for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))

            created = tagged = already_tagged = missing = retired = ambiguous = 0
            with transaction.atomic():
                result = tag_srd_items(club)

                created = len(result.tags_created)
                tagged = result.tagged
                already_tagged = result.already_tagged
                missing = len(result.missing)
                retired = len(result.retired)
                ambiguous = len(result.ambiguous)

                if result.tags_created:
                    self.stdout.write(f"  Tags created: {', '.join(result.tags_created)}")

                for name, tag_names in result.changes:
                    self.stdout.write(f'  "{name}": tags added {", ".join(tag_names)}')

                for name in result.missing:
                    self.stdout.write(f'  "{name}": not in club, skipping')
                for name in result.retired:
                    self.stdout.write(f'  "{name}": retired, skipping')
                for name in result.ambiguous:
                    self.stdout.write(f'  "{name}": ambiguous name, skipping')

                if not apply:
                    transaction.set_rollback(True)
                    self.stdout.write(self.style.WARNING("Dry run complete - rolled back"))
                else:
                    record_catch_up(club, "seed_item_tags")

            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))
            self.stdout.write(f"  Tags created: {created}")
            self.stdout.write(f"  Items tagged: {tagged}")
            self.stdout.write(f"  Already tagged: {already_tagged}")
            self.stdout.write(f"  Not in club: {missing}")
            if retired:
                self.stdout.write(f"  Retired: {retired}")
            if ambiguous:
                self.stdout.write(f"  Ambiguous name: {ambiguous}")

            total_created += created
            total_tagged += tagged
            total_already += already_tagged
            total_missing += missing
            total_retired += retired
            total_ambiguous += ambiguous

        if target_all:
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("All clubs done."))
            self.stdout.write(f"  Tags created: {total_created}")
            self.stdout.write(f"  Items tagged: {total_tagged}")
            self.stdout.write(f"  Already tagged: {total_already}")
            self.stdout.write(f"  Not in club: {total_missing}")
            if total_retired:
                self.stdout.write(f"  Retired: {total_retired}")
            if total_ambiguous:
                self.stdout.write(f"  Ambiguous name: {total_ambiguous}")

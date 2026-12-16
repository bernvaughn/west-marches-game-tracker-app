"""Management command to seed the default starting equipment templates."""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up, record_key
from starting_equipment.seeding import (
    DEFAULT_TEMPLATE_NAME,
    LEGACY_TEMPLATE_NAME,
    StartingEquipmentSeedError,
    seed_default_starting_equipment,
)


class Command(BaseCommand):
    help = (
        "Create the '2024 D&D Default' (active) and '2014 D&D Default' (inactive) starting "
        "equipment templates for a club that has none. A club that already has the 2024 "
        "template gets no new template (use seed_rules_edition_templates). "
        "--name seeds one template."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--club",
            type=str,
            help="Club slug to create the template in (default: first club or 'demo')",
        )
        parser.add_argument(
            "--name",
            type=str,
            default=None,
            help="Seed only this template. '2014 D&D Default' gets the 2014 kits, "
            "any other name gets the 2024 kits (default: seed both default templates).",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Update existing template entries instead of skipping",
        )

    def handle(self, *args, **options):
        club_slug = options["club"]
        template_name = options["name"]
        force = options["force"]

        # Get or create club
        if club_slug:
            try:
                club = Club.objects.get(slug=club_slug)
            except Club.DoesNotExist as err:
                raise CommandError(f"Club with slug '{club_slug}' does not exist.") from err
        else:
            club = Club.objects.first()
            if not club:
                raise CommandError("No clubs exist. Create a club first or specify --club.")
            self.stdout.write(f"Using club: {club.name} ({club.slug})")

        try:
            with transaction.atomic():
                summary = seed_default_starting_equipment(club, name=template_name, force=force)
                if template_name is None:
                    if force:
                        record_catch_up(club, "seed_starting_equipment")
                    else:
                        record_key(club, "starting_equipment", source="command")
        except StartingEquipmentSeedError as err:
            raise CommandError(str(err)) from err

        shown = template_name or DEFAULT_TEMPLATE_NAME
        if summary.template_created:
            self.stdout.write(f"Created template: {shown}")
            if summary.legacy_template_created:
                self.stdout.write(f"Created template: {LEGACY_TEMPLATE_NAME}")
        else:
            self.stdout.write(f"Template exists: {shown}")
            if summary.skipped:
                self.stdout.write(
                    self.style.WARNING("Template already exists. Use --force to update entries.")
                )
                return

        if summary.items_created:
            self.stdout.write(f"Created {summary.items_created} new items")

        self.stdout.write(
            f"Class entries: {summary.class_entries_created} created, "
            f"{summary.class_entries_updated} updated"
        )
        self.stdout.write(
            f"Background entries: {summary.background_entries_created} created, "
            f"{summary.background_entries_updated} updated"
        )
        self.stdout.write(
            f"Level coins: {summary.level_coins_created} created, "
            f"{summary.level_coins_updated} updated"
        )
        self.stdout.write(
            f"Magic entitlements: {summary.magic_entitlements_created} created, "
            f"{summary.magic_entitlements_updated} updated"
        )
        if summary.packs_configured:
            self.stdout.write(f"Packs configured: {summary.packs_configured}")

        self.stdout.write(self.style.SUCCESS(f"Successfully seeded '{shown}' template"))

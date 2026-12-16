"""Catch-up command: add the gold-only amounts to existing "2024 D&D Default" templates.

Dry run by default; use ``--apply`` to write. Only clubs that already have the
separate "2014 D&D Default" template are touched: without it, "2024 D&D Default" may
still hold the 2014 kits. Only blank amounts on entries from level 1 are filled. An
amount an admin cleared is blank, so running this again puts it back.
"""

from django.core.management.base import BaseCommand, CommandError

from accounts.models import Club
from core.catch_up import record_catch_up
from starting_equipment.kits_2024_backgrounds import BACKGROUND_EQUIPMENT_2024
from starting_equipment.kits_2024_classes import CLASS_EQUIPMENT_2024
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentClassEntry,
    StartingEquipmentTemplate,
)
from starting_equipment.seeding import DEFAULT_TEMPLATE_NAME, LEGACY_TEMPLATE_NAME


class Command(BaseCommand):
    help = "Fill blank gold-instead-of-kit amounts in '2024 D&D Default'. Dry run by default."

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--club", type=str, help="Club slug to catch up.")
        group.add_argument("--all", action="store_true", help="Catch up every club.")
        parser.add_argument("--apply", action="store_true", help="Write the changes.")

    def handle(self, *args, **options):
        if options["all"]:
            clubs = list(Club.objects.order_by("slug"))
        else:
            clubs = list(Club.objects.filter(slug=options["club"]))
            if not clubs:
                raise CommandError(f"Club with slug '{options['club']}' does not exist.")
        sources = (
            (StartingEquipmentClassEntry, "class_option", CLASS_EQUIPMENT_2024),
            (StartingEquipmentBackgroundEntry, "background_option", BACKGROUND_EQUIPMENT_2024),
        )
        for club in clubs:
            templates = StartingEquipmentTemplate.objects.filter(club=club)
            if not templates.filter(name=LEGACY_TEMPLATE_NAME).exists():
                self.stdout.write(
                    f"{club.slug}: skipped, no '{LEGACY_TEMPLATE_NAME}' template. Run "
                    "seed_rules_edition_templates first, or set the amounts by hand."
                )
                continue
            count = 0
            for model, field, kits in sources:
                entries = model.objects.filter(
                    template__club=club,
                    template__name=DEFAULT_TEMPLATE_NAME,
                    gold_option_cp__isnull=True,
                ).select_related(field)
                if model is StartingEquipmentClassEntry:
                    entries = entries.filter(min_level=1)
                for entry in entries:
                    kit = kits.get(getattr(entry, field).name)
                    if not kit or not kit["items"]:
                        continue
                    count += 1
                    if options["apply"]:
                        entry.gold_option_cp = kit["option_b_cp"]
                        entry.save(update_fields=["gold_option_cp"])
            if options["apply"]:
                record_catch_up(club, "seed_gold_options")
            self.stdout.write(f"{club.slug}: {count} entries")
        self.stdout.write("Applied." if options["apply"] else "Dry run, nothing written.")

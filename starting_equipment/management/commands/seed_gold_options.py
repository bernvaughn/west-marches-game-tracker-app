"""Catch-up command: add the gold-only amounts to existing "2024 D&D Default" templates.

Dry run by default; use ``--apply`` to write. Only entries with a blank amount are
filled, so an admin's own amounts are kept and a second run changes nothing.
"""

from django.core.management.base import BaseCommand, CommandError

from accounts.models import Club
from starting_equipment.kits_2024_backgrounds import BACKGROUND_EQUIPMENT_2024
from starting_equipment.kits_2024_classes import CLASS_EQUIPMENT_2024
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentClassEntry,
)
from starting_equipment.seeding import DEFAULT_TEMPLATE_NAME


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
            count = 0
            for model, field, kits in sources:
                entries = model.objects.filter(
                    template__club=club,
                    template__name=DEFAULT_TEMPLATE_NAME,
                    gold_option_cp__isnull=True,
                ).select_related(field)
                for entry in entries:
                    kit = kits.get(getattr(entry, field).name)
                    if not kit or not kit["items"]:
                        continue
                    count += 1
                    if options["apply"]:
                        entry.gold_option_cp = kit["option_b_cp"]
                        entry.save(update_fields=["gold_option_cp"])
            self.stdout.write(f"{club.slug}: {count} entries")
        self.stdout.write("Applied." if options["apply"] else "Dry run, nothing written.")

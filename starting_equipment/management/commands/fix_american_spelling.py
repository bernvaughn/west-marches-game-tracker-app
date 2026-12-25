"""Change the saved 2014 template description from "armour" to "armor".

Dry run by default: the whole run executes in one transaction and is rolled back
unless ``--apply`` is given. Running it twice changes nothing.

Per club it sets the new description on the "2014 D&D Default" template, but only
when the description still equals one of the two old site defaults. A description
that the club edited stays.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from starting_equipment.models import StartingEquipmentTemplate
from starting_equipment.seeding import LEGACY_TEMPLATE_DESCRIPTION, LEGACY_TEMPLATE_NAME

COMMAND_NAME = "fix_american_spelling"

# Both old site defaults are literals on purpose: they must not follow later changes.
OLD_DEFAULT_DESCRIPTIONS = (
    # Seeded before fix_srd_prices_and_2014_kits.
    (
        "Holds the 2014 style starting kits, with weapon and armour choices and small coin "
        "amounts. Set it active to give these kits to new claims."
    ),
    # Seeded until the American spelling fix.
    (
        "Holds the 2014 style starting kits, with weapon and armour choices and small coin "
        "amounts. Only Acolyte, the one SRD 5.1 background, has items. The other backgrounds "
        "give coins only. Set it active to give these kits to new claims."
    ),
)


class Command(BaseCommand):
    help = (
        'Change "armour" to "armor" in the saved 2014 template description. '
        "Dry run by default; use --apply to write. Changes only an old site default."
    )

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--club", type=str, help="Club slug to fix.")
        group.add_argument("--all", action="store_true", help="Fix every club.")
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
            try:
                clubs = [Club.objects.get(slug=options["club"])]
            except Club.DoesNotExist as err:
                raise CommandError(f"Club with slug '{options['club']}' does not exist.") from err

        for club in clubs:
            self.stdout.write(f"Fixing American spelling for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))
            with transaction.atomic():
                counts = self._fix_description(club)
                if apply:
                    record_catch_up(club, COMMAND_NAME)
                else:
                    transaction.set_rollback(True)
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))
            for label, value in counts.items():
                self.stdout.write(f"  {label}: {value}")

    def _fix_description(self, club) -> dict[str, int]:
        counts = {"Descriptions updated": 0, "Descriptions kept (club edit)": 0}
        template = StartingEquipmentTemplate.objects.filter(
            club=club, name=LEGACY_TEMPLATE_NAME
        ).first()
        if template is None:
            self.stdout.write(f'  No "{LEGACY_TEMPLATE_NAME}" template, skipping')
        elif template.description in OLD_DEFAULT_DESCRIPTIONS:
            template.description = LEGACY_TEMPLATE_DESCRIPTION
            template.save(update_fields=["description"])
            counts["Descriptions updated"] += 1
            self.stdout.write("  Template description updated")
        elif template.description == LEGACY_TEMPLATE_DESCRIPTION:
            self.stdout.write("  Template description: already done")
        else:
            counts["Descriptions kept (club edit)"] += 1
            self.stdout.write("  Template description kept (club edit)")
        return counts

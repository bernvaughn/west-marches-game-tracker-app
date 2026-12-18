"""Fill SRD armor numbers on a club's armor and shield items.

Dry run by default: the run happens in one transaction that rolls back unless ``--apply``
is given. Use ``--club <slug>`` or ``--all``. An item is filled only when its base AC,
Dexterity rule and AC bonus are all blank and its name matches an SRD name exactly.
Every other matching item is reported as kept. Running it twice changes nothing.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from items.srd_armor import seed_srd_armor


class Command(BaseCommand):
    help = (
        "Fill SRD base AC, Dexterity rule and AC bonus on blank armor items. "
        "Dry run by default; use --apply to write."
    )

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--club", type=str, help="Club slug.")
        group.add_argument("--all", action="store_true", help="Every club.")
        parser.add_argument("--apply", action="store_true", help="Write the changes.")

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
            self.stdout.write(f"Armor numbers for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))
            with transaction.atomic():
                result = seed_srd_armor(club)
                if apply:
                    record_catch_up(club, "seed_item_armor")
                else:
                    transaction.set_rollback(True)
            for name in result.filled:
                self.stdout.write(f'  "{name}": filled')
            for name in result.kept:
                self.stdout.write(f'  "{name}": kept, armor data already set')
            self.stdout.write(f"  Filled: {len(result.filled)}")
            self.stdout.write(f"  Kept: {len(result.kept)}")
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))

"""Fill SRD weapon stats on a club's weapon items.

Dry run by default: the run happens in one transaction that rolls back unless ``--apply``
is given. Use ``--club <slug>`` or ``--all``. An item is filled only when all its weapon
fields are blank and its name matches an SRD name exactly.
An SRD weapon that no starting kit holds is created when the club has no item of that name.
Every other matching item is reported as kept. Running it twice changes nothing.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from items.srd_tags import tag_named_items
from items.srd_weapons import seed_srd_weapons


class Command(BaseCommand):
    help = "Fill SRD weapon stats on blank weapon items. Dry run by default; use --apply to write."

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
            self.stdout.write(f"Weapon stats for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))
            with transaction.atomic():
                result = seed_srd_weapons(club)
                if apply:
                    tag_named_items(club, result.created)
                    record_catch_up(club, "seed_item_weapons")
                else:
                    transaction.set_rollback(True)
            for name in result.created:
                self.stdout.write(f'  "{name}": created')
            for name in result.filled:
                self.stdout.write(f'  "{name}": filled')
            for name in result.kept:
                self.stdout.write(f'  "{name}": kept, weapon data already set')
            self.stdout.write(f"  Created: {len(result.created)}")
            self.stdout.write(f"  Filled: {len(result.filled)}")
            self.stdout.write(f"  Kept: {len(result.kept)}")
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))

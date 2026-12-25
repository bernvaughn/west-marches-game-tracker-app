"""Create the SRD Common magic items a club lacks.

Dry run by default: the run happens in one transaction that rolls back unless ``--apply``
is given. Use ``--club <slug>`` or ``--all``. A name that the club already has, in any case
and retired or not, is kept as it is. Running it twice changes nothing.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from items.srd_common_magic import seed_srd_common_magic


class Command(BaseCommand):
    help = "Create missing SRD Common magic items. Dry run by default; use --apply to write."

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
            self.stdout.write(f"Common magic items for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))
            with transaction.atomic():
                result = seed_srd_common_magic(club)
                if apply:
                    record_catch_up(club, "seed_srd_common_magic")
                else:
                    transaction.set_rollback(True)
            for name in result.created:
                self.stdout.write(f'  "{name}": created')
            for name in result.kept:
                self.stdout.write(f'  "{name}": kept, the club already has this name')
            self.stdout.write(f"  Created: {len(result.created)}")
            self.stdout.write(f"  Kept: {len(result.kept)}")
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))

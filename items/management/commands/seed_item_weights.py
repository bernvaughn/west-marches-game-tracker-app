"""Backfill SRD weights onto seeded items whose weight is blank for a club.

Dry run by default: the whole run executes inside one transaction and is
rolled back unless ``--apply`` is given, so a dry run shows exactly what an
apply would do without writing anything. Running it twice changes nothing.

Use ``--club <slug>`` to backfill one club or ``--all`` to backfill every
club. Exactly one of them is required.

Per club it:
1. Builds ``{name: weight_hundredths}`` from ``shops/gear.GENERAL_STORE_GEAR``
   and ``starting_equipment.seeding.STARTING_EQUIPMENT_WEIGHTS``.
2. For each seeded name with a weight, finds the club item by exact name:
   - missing: skipped, counted as "not in club"
   - retired: skipped, counted as "retired" (retired items are never touched)
   - more than one item with that name: skipped, counted as "ambiguous"
   - weight already set: skipped, counted as "already set" (a weight an admin
     set is never overwritten, even if it differs from the SRD value)
   - blank weight: set and saved, counted as "filled"
3. Prints each change, then counts.

Safe to run once per existing club per deploy (dry run first, then
``--apply``). Idempotent: a second apply run fills nothing.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from items.models import Item
from shops.gear import GENERAL_STORE_GEAR
from starting_equipment.seeding import STARTING_EQUIPMENT_WEIGHTS


def _seed_weight_map() -> dict[str, int]:
    """Build ``{seeded name: weight in hundredths of a pound}``."""
    weights: dict[str, int] = {}
    for gear in GENERAL_STORE_GEAR:
        if gear.weight_lb is not None:
            weights[gear.name] = round(gear.weight_lb * 100)
    for name, weight_lb in STARTING_EQUIPMENT_WEIGHTS.items():
        if weight_lb is not None:
            weights[name] = round(weight_lb * 100)
    return weights


class Command(BaseCommand):
    help = (
        "Backfill SRD weights onto seeded items whose weight is blank for a club. "
        "Dry run by default; use --apply to write. Never overwrites an admin-set weight."
    )

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--club", type=str, help="Club slug to backfill.")
        group.add_argument(
            "--all",
            action="store_true",
            help="Backfill every club.",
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

        seed_weights = _seed_weight_map()

        total_filled = total_already = total_not_in = total_retired = total_ambiguous = 0
        for club in clubs:
            self.stdout.write(f"Seeding item weights for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))

            filled = already_set = not_in_club = retired = ambiguous = 0
            with transaction.atomic():
                for name, weight_hundredths in sorted(seed_weights.items()):
                    items = list(Item.objects.filter(club=club, name=name))
                    if not items:
                        not_in_club += 1
                        self.stdout.write(f'  "{name}": not in club, skipping')
                        continue
                    if len(items) > 1:
                        ambiguous += 1
                        self.stdout.write(
                            f'  "{name}": {len(items)} items share this name, skipping'
                        )
                        continue
                    item = items[0]
                    if item.retired:
                        retired += 1
                        self.stdout.write(f'  "{name}": retired, skipping')
                        continue
                    if item.weight_hundredth_lb is not None:
                        already_set += 1
                        self.stdout.write(
                            f'  "{name}": weight already set '
                            f"({item.weight_hundredth_lb / 100:.2f} lb), not overwritten"
                        )
                        continue
                    item.weight_hundredth_lb = weight_hundredths
                    item.save(update_fields=["weight_hundredth_lb"])
                    filled += 1
                    self.stdout.write(f'  "{name}": weight set to {weight_hundredths / 100:.2f} lb')

                if not apply:
                    transaction.set_rollback(True)
                    self.stdout.write(self.style.WARNING("Dry run complete - rolled back"))

            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))
            self.stdout.write(f"  Weights filled: {filled}")
            self.stdout.write(f"  Already set: {already_set}")
            self.stdout.write(f"  Not in club: {not_in_club}")
            if retired:
                self.stdout.write(f"  Retired: {retired}")
            if ambiguous:
                self.stdout.write(f"  Ambiguous name: {ambiguous}")

            total_filled += filled
            total_already += already_set
            total_not_in += not_in_club
            total_retired += retired
            total_ambiguous += ambiguous

        if target_all:
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("All clubs done."))
            self.stdout.write(f"  Weights filled: {total_filled}")
            self.stdout.write(f"  Already set: {total_already}")
            self.stdout.write(f"  Not in club: {total_not_in}")
            if total_retired:
                self.stdout.write(f"  Retired: {total_retired}")
            if total_ambiguous:
                self.stdout.write(f"  Ambiguous name: {total_ambiguous}")

"""Backfill SRD weights onto seeded items whose weight is blank for a club.

Dry run by default: the whole run executes inside one transaction and is
rolled back unless ``--apply`` is given, so a dry run shows exactly what an
apply would do without writing anything. Running it twice changes nothing.

Use ``--club <slug>`` to backfill one club or ``--all`` to backfill every
club. Exactly one of them is required.

Per club it:
1. Builds ``{name: (weight_hundredths, weight_units)}`` from the SRD seed
   tables (``shops/gear.GENERAL_STORE_GEAR``,
   ``starting_equipment.seeding.STARTING_EQUIPMENT_WEIGHTS``,
   and ``items.seed_weights.STACKED_SEED_WEIGHTS``).
2. For each seeded name with a weight, finds the club item by exact name:
   - missing: skipped, counted as "not in club"
   - retired: skipped, counted as "retired" (retired items are never touched)
   - more than one item with that name: skipped, counted as "ambiguous"
   - blank weight: set weight and weight_units, counted as "filled"
   - stacked item with weight_units == 1 and weight matching a known stale value:
     correct weight and weight_units, counted as "corrected"
   - weight already set (and not a stale stacked item): skipped, counted as
     "already set" (a weight an admin set is never overwritten)
3. Prints each change, then counts.

Safe to run once per existing club per deploy (dry run first, then
``--apply``). Idempotent: a second apply run changes nothing because
corrections set weight_units != 1.

SRD weight fixes (U154): seven seeded items had a weight that the SRD does not
give (Waterskin, Manacles, Pole, Pot Iron, Ram Portable, Bullseye Lantern,
Emblem). A row is corrected only while it still holds the old seeded value, so
a weight an admin changed stays. The Emblem has no SRD weight, so its old 5 lb
is cleared to blank.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from items.models import Item
from items.seed_weights import STACKED_SEED_WEIGHTS, STARTING_EQUIPMENT_WEIGHTS
from shops.gear import GENERAL_STORE_GEAR


def _seed_weight_map() -> dict[str, tuple[int, int]]:
    """Build ``{seeded name: (weight in hundredths of a pound, weight_units)}``."""
    weights: dict[str, tuple[int, int]] = {}

    # General Store gear (non-stacked items have weight_units=1)
    for gear in GENERAL_STORE_GEAR:
        if gear.weight_lb is not None:
            weights[gear.name] = (round(gear.weight_lb * 100), gear.weight_units)

    # Starting equipment non-stacked items (weight_units=1)
    for name, weight_lb in STARTING_EQUIPMENT_WEIGHTS.items():
        if weight_lb is not None:
            weights[name] = (round(weight_lb * 100), 1)

    # Stacked items with bundle weights (from STACKED_SEED_WEIGHTS)
    for name, (weight_lb, weight_units) in STACKED_SEED_WEIGHTS.items():
        weights[name] = (round(weight_lb * 100), weight_units)

    return weights


# Known stale weight values (weight_hundredth_lb) for stacked items that were
# seeded with weight_units=1 and per-unit weight. These are the exact old
# seeded values that should be corrected.
STALE_WEIGHTS: dict[str, set[int]] = {
    "Ball Bearings": {100, 1},  # 1.00 lb or 0.01 lb per ball
    "Caltrops": {100, 10},  # 1.00 lb or 0.10 lb per caltrop
    "Spikes, Iron": {500},  # 5.00 lb per spike
    "Crossbow Bolts": {10},  # 0.10 lb per bolt
    "Arrows": {5},  # 0.05 lb per arrow
}

# Old seeded weights (weight_hundredth_lb) of non-stacked items that differed
# from the SRD. A row is corrected only while it still holds this exact value.
STALE_SRD_WEIGHTS: dict[str, int] = {
    "Waterskin": 100,
    "Manacles": 200,
    "Pole": 400,
    "Pot, Iron": 200,
    "Ram, Portable": 3000,
    "Lantern, Bullseye": 300,
}

# Items the SRD gives no weight: the old seeded weight is cleared.
STALE_SRD_BLANKED: dict[str, int] = {"Emblem (Holy Symbol)": 500}


class Command(BaseCommand):
    help = (
        "Backfill SRD weights onto seeded items whose weight is blank for a club. "
        "Also corrects known stale stacked-item weights (weight_units=1 with old per-unit values). "
        "Dry run by default; use --apply to write. Never overwrites an admin-set weight "
        "other than the listed stale values."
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

        total_filled = total_corrected = total_already = total_not_in = total_retired = (
            total_ambiguous
        ) = 0
        for club in clubs:
            self.stdout.write(f"Seeding item weights for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))

            filled = corrected = already_set = not_in_club = retired = ambiguous = 0
            with transaction.atomic():
                for name, (weight_hundredths, weight_units) in sorted(seed_weights.items()):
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

                    # Check if this is a stale item that needs correction
                    is_stale = (
                        item.is_stacked
                        and item.weight_units == 1
                        and item.weight_hundredth_lb is not None
                        and item.weight_hundredth_lb in STALE_WEIGHTS.get(name, set())
                    ) or (
                        not item.is_stacked
                        and item.weight_units == 1
                        and item.weight_hundredth_lb is not None
                        and item.weight_hundredth_lb == STALE_SRD_WEIGHTS.get(name)
                    )

                    if item.weight_hundredth_lb is not None and not is_stale:
                        already_set += 1
                        self.stdout.write(
                            f'  "{name}": weight already set '
                            f"({item.weight_hundredth_lb / 100:.2f} lb per "
                            f"{item.weight_units}), not overwritten"
                        )
                        continue

                    if is_stale:
                        old_w = item.weight_hundredth_lb
                        old_u = item.weight_units
                        item.weight_hundredth_lb = weight_hundredths
                        item.weight_units = weight_units
                        item.save(update_fields=["weight_hundredth_lb", "weight_units"])
                        corrected += 1
                        self.stdout.write(
                            f'  "{name}": corrected {old_w / 100:.2f} lb per {old_u} -> '
                            f"{weight_hundredths / 100:.2f} lb per {weight_units:,}"
                        )
                    else:
                        item.weight_hundredth_lb = weight_hundredths
                        if item.is_stacked:
                            item.weight_units = weight_units
                            item.save(update_fields=["weight_hundredth_lb", "weight_units"])
                        else:
                            item.save(update_fields=["weight_hundredth_lb"])
                        filled += 1
                        self.stdout.write(
                            f'  "{name}": weight set to '
                            f"{weight_hundredths / 100:.2f} lb per {weight_units:,}"
                        )

                if not apply:
                    transaction.set_rollback(True)
                    self.stdout.write(self.style.WARNING("Dry run complete - rolled back"))
                else:
                    record_catch_up(club, "seed_item_weights")

            for name, old_weight in sorted(STALE_SRD_BLANKED.items()):
                item = Item.objects.filter(club=club, name=name, retired=False).first()
                if (
                    item is not None
                    and Item.objects.filter(club=club, name=name).count() == 1
                    and not item.is_stacked
                    and item.weight_hundredth_lb == old_weight
                ):
                    if apply:
                        item.weight_hundredth_lb = None
                        item.save(update_fields=["weight_hundredth_lb"])
                    corrected += 1
                    self.stdout.write(
                        f'  "{name}": cleared {old_weight / 100:.2f} lb (no SRD weight)'
                    )

            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))
            self.stdout.write(f"  Weights filled: {filled}")
            self.stdout.write(f"  Weights corrected: {corrected}")
            self.stdout.write(f"  Already set: {already_set}")
            self.stdout.write(f"  Not in club: {not_in_club}")
            if retired:
                self.stdout.write(f"  Retired: {retired}")
            if ambiguous:
                self.stdout.write(f"  Ambiguous name: {ambiguous}")

            total_filled += filled
            total_corrected += corrected
            total_already += already_set
            total_not_in += not_in_club
            total_retired += retired
            total_ambiguous += ambiguous

        if target_all:
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("All clubs done."))
            self.stdout.write(f"  Weights filled: {total_filled}")
            self.stdout.write(f"  Weights corrected: {total_corrected}")
            self.stdout.write(f"  Already set: {total_already}")
            self.stdout.write(f"  Not in club: {total_not_in}")
            if total_retired:
                self.stdout.write(f"  Retired: {total_retired}")
            if total_ambiguous:
                self.stdout.write(f"  Ambiguous name: {total_ambiguous}")

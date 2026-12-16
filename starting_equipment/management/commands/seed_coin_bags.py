"""Catch-up command: give existing clubs coin bags for starting equipment level rows.

Dry run by default: one transaction per club, rolled back unless ``--apply`` is
given, so a dry run shows exactly what an apply would do without writing anything.
Running it twice changes nothing.

Use ``--club <slug>`` to catch up one club or ``--all`` to catch up every club.
Exactly one of them is required.

Per club it:

Step 1: for each of the four coin bags, match by exact name per club.
- missing: create (value 0, container, coin range), count "created"
- one active row: leave as is, count "present", keep in the bags map
- one retired row: skip, count "retired"
- two or more rows: skip, count "ambiguous"

Step 2: for each template, for each level row whose coins_cp equals the old
seeded value for its band and no bag is set: set coins_cp=0 and the bag.
Rows with other values are left and listed. Rows that already hold a bag are
skipped. Rows whose bag is retired or ambiguous are left and listed as
"bag unavailable". Never create missing rows.

Prints per-change lines and counts. Ledger and inventories are never touched.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from items.models import Item
from starting_equipment.coin_bags import COIN_BAGS, OLD_SEEDED_COINS_CP, bag_for_level
from starting_equipment.models import StartingEquipmentLevelCoins


class Command(BaseCommand):
    help = (
        "Catch-up command: give existing clubs coin bags for starting equipment "
        "level rows. Dry run by default; use --apply to write. Never touches ledger "
        "or inventories."
    )

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--club", type=str, help="Club slug to catch up.")
        group.add_argument(
            "--all",
            action="store_true",
            help="Catch up every club.",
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

        total_created = total_present = total_retired = total_ambiguous = 0
        total_converted = total_already = total_edited = total_bag_unavailable = 0

        for club in clubs:
            self.stdout.write(f"Seeding coin bags for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))

            created = present = retired = ambiguous = 0
            converted = already_has_bag = edited = bag_unavailable = 0
            bags: dict[str, Item] = {}

            with transaction.atomic():
                # Step 1: ensure the four bag items exist
                for bag in COIN_BAGS:
                    items = list(Item.objects.filter(club=club, name=bag.name))
                    if not items:
                        item = Item.objects.create(
                            club=club,
                            name=bag.name,
                            value_cp=0,
                            is_container=True,
                            **bag.coin_range,
                        )
                        created += 1
                        bags[bag.name] = item
                        self.stdout.write(
                            f'  bag created: "{bag.name}" '
                            f"(value 0, container, {bag.coins_min_cp}-{bag.coins_max_cp} cp)"
                        )
                        continue
                    if len(items) > 1:
                        ambiguous += 1
                        self.stdout.write(
                            f'  "{bag.name}": {len(items)} items share this name, skipping'
                        )
                        continue
                    item = items[0]
                    if item.retired:
                        retired += 1
                        self.stdout.write(f'  "{bag.name}": retired, skipping')
                        continue
                    present += 1
                    bags[bag.name] = item
                    self.stdout.write(f'  "{bag.name}": present, leaving as is')

                # Step 2: convert level rows that still hold the old seeded value
                rows = (
                    StartingEquipmentLevelCoins.objects.filter(template__club=club)
                    .select_related("template")
                    .order_by("template__name", "template_id", "level")
                )
                for row in rows:
                    if row.coin_bag_id is not None:
                        already_has_bag += 1
                        self.stdout.write(
                            f'  Template "{row.template.name}" level {row.level}: '
                            f"already has bag {row.coin_bag.name}, skipping"
                        )
                        continue

                    bag = bag_for_level(row.level)
                    if bag is None:
                        # Levels outside 2-20 cannot exist (validators), but treat
                        # None as "other value" for safety.
                        edited += 1
                        self.stdout.write(
                            f'  Template "{row.template.name}" level {row.level}: '
                            f"{row.coins_cp} cp, no band for this level, leaving"
                        )
                        continue

                    old_value = OLD_SEEDED_COINS_CP[bag.name]
                    if row.coins_cp != old_value:
                        edited += 1
                        self.stdout.write(
                            f'  Template "{row.template.name}" level {row.level}: '
                            f"{row.coins_cp} cp != {old_value} cp old seeded value, leaving"
                        )
                        continue

                    if bag.name not in bags:
                        # Bag is retired or ambiguous - never granted by this command.
                        bag_unavailable += 1
                        self.stdout.write(
                            f'  Template "{row.template.name}" level {row.level}: '
                            f"{row.coins_cp} cp, bag '{bag.name}' unavailable, leaving"
                        )
                        continue

                    row.coins_cp = 0
                    row.coin_bag = bags[bag.name]
                    row.save(update_fields=["coins_cp", "coin_bag"])
                    converted += 1
                    self.stdout.write(
                        f'  Template "{row.template.name}" level {row.level}: '
                        f"{old_value} cp -> {bag.name}"
                    )

                if apply:
                    record_catch_up(club, "seed_coin_bags")
                else:
                    transaction.set_rollback(True)
                    self.stdout.write(self.style.WARNING("Dry run complete - rolled back"))

            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))
            self.stdout.write(f"  Bags created: {created}")
            self.stdout.write(f"  Bags present: {present}")
            if retired:
                self.stdout.write(f"  Bags retired: {retired}")
            if ambiguous:
                self.stdout.write(f"  Bags ambiguous: {ambiguous}")
            self.stdout.write(f"  Rows converted: {converted}")
            self.stdout.write(f"  Already has bag: {already_has_bag}")
            if edited:
                self.stdout.write(f"  Edited rows left alone: {edited}")
            if bag_unavailable:
                self.stdout.write(f"  Bag unavailable: {bag_unavailable}")

            total_created += created
            total_present += present
            total_retired += retired
            total_ambiguous += ambiguous
            total_converted += converted
            total_already += already_has_bag
            total_edited += edited
            total_bag_unavailable += bag_unavailable

        if target_all:
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("All clubs done."))
            self.stdout.write(f"  Bags created: {total_created}")
            self.stdout.write(f"  Bags present: {total_present}")
            if total_retired:
                self.stdout.write(f"  Bags retired: {total_retired}")
            if total_ambiguous:
                self.stdout.write(f"  Bags ambiguous: {total_ambiguous}")
            self.stdout.write(f"  Rows converted: {total_converted}")
            self.stdout.write(f"  Already has bag: {total_already}")
            if total_edited:
                self.stdout.write(f"  Edited rows left alone: {total_edited}")
            if total_bag_unavailable:
                self.stdout.write(f"  Bag unavailable: {total_bag_unavailable}")

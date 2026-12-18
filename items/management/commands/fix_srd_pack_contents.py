"""Bring existing clubs up to date with the SRD 5.2.1 pack contents.

Dry run by default: the whole run executes in one transaction and is rolled back
unless ``--apply`` is given. Running it twice changes nothing.

Per club it:
1. Rebuilds each of the seven packs with the SRD 5.2.1 contents, but only when the
   pack's slots still equal the old seeded slots (``OLD_PACKS``). A pack that a club
   edited, or that has no slots, stays as it is.
2. Sets the Bell price from 10 cp to 100 cp when it still holds the old seeded price.

Items are never deleted. The old pack-only items stay in the catalogue. Run it after
``rename_seeded_items``: a club that never ran it has old item names in its slots.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from items.containers import validate_container_config
from items.models import Item
from items.pack_seeding import GEAR_BY_NAME, PACKS, build_pack_slots, slot_options

COMMAND_NAME = "fix_srd_pack_contents"

OLD_BELL_CP = 10
NEW_BELL_CP = 100

CASES = [("Map Case", 1, 1), ("Scroll Case", 1, 1)]

# The packs as they were seeded before this fix, copied from items/pack_seeding.py
# at 5a23f5cc. Each pack is a list of slots in position order. Each slot is a list
# of (item name, qty_min, qty_max) options. This is a literal on purpose: it must
# not follow later changes to PACKS.
OLD_PACKS = {
    "Diplomat's Pack": [
        [("Chest", 1, 1)],
        CASES,
        CASES,
        [("Fine Clothes", 1, 1)],
        [("Ink (1 oz)", 1, 1)],
        [("Ink Pen", 1, 1)],
        [("Lamp", 1, 1)],
        [("Oil (flask)", 2, 2)],
        [("Paper (one sheet)", 5, 5)],
        [("Perfume (vial)", 1, 1)],
        [("Sealing Wax", 1, 1)],
        [("Soap", 1, 1)],
    ],
    "Explorer's Pack": [
        [("Backpack", 1, 1)],
        [("Bedroll", 1, 1)],
        [("Mess kit", 1, 1)],
        [("Tinderbox", 1, 1)],
        [("Torch", 10, 10)],
        [("Ration", 10, 10)],
        [("Waterskin", 1, 1)],
        [("Hempen rope (50 ft)", 1, 1)],
    ],
    "Priest's Pack": [
        [("Backpack", 1, 1)],
        [("Blanket", 1, 1)],
        [("Candle", 10, 10)],
        [("Tinderbox", 1, 1)],
        [("Alms box", 1, 1)],
        [("Block of incense", 2, 2)],
        [("Censer", 1, 1)],
        [("Vestments", 1, 1)],
        [("Ration", 2, 2)],
        [("Waterskin", 1, 1)],
    ],
    "Dungeoneer's Pack": [
        [("Backpack", 1, 1)],
        [("Crowbar", 1, 1)],
        [("Hammer", 1, 1)],
        [("Piton", 10, 10)],
        [("Torch", 10, 10)],
        [("Tinderbox", 1, 1)],
        [("Ration", 10, 10)],
        [("Waterskin", 1, 1)],
        [("Hempen rope (50 ft)", 1, 1)],
    ],
    "Burglar's Pack": [
        [("Backpack", 1, 1)],
        [("Ball bearings (1,000)", 1, 1)],
        [("String (10 ft)", 1, 1)],
        [("Bell", 1, 1)],
        [("Candle", 5, 5)],
        [("Crowbar", 1, 1)],
        [("Hammer", 1, 1)],
        [("Piton", 10, 10)],
        [("Hooded lantern", 1, 1)],
        [("Oil (flask)", 2, 2)],
        [("Ration", 5, 5)],
        [("Tinderbox", 1, 1)],
        [("Waterskin", 1, 1)],
        [("Hempen rope (50 ft)", 1, 1)],
    ],
    "Scholar's Pack": [
        [("Backpack", 1, 1)],
        [("Book", 1, 1)],
        [("Ink pen", 1, 1)],
        [("Ink (1 oz)", 1, 1)],
        [("Parchment (10 sheets)", 1, 1)],
        [("Little bag of sand", 1, 1)],
        [("Small knife", 1, 1)],
    ],
    "Entertainer's Pack": [
        [("Backpack", 1, 1)],
        [("Bedroll", 1, 1)],
        [("Costume", 2, 2)],
        [("Ration", 5, 5)],
        [("Waterskin", 1, 1)],
        [("Lute (Musical Instrument)", 1, 1)],
        [("Mirror", 1, 1)],
    ],
}


def _shape(slots) -> list[frozenset]:
    """Reduce slots to comparable option sets (names compared case-insensitively)."""
    return [frozenset((n.lower(), lo, hi) for n, lo, hi in options) for options in slots]


def _current_shape(pack: Item) -> list[frozenset] | None:
    """Return the pack's slots as option sets, or None if a slot is not a plain seeded slot."""
    shape = []
    for position, slot in enumerate(pack.slots.order_by("position", "pk")):
        if slot.position != position or slot.chance_pct != 100 or slot.unknown:
            return None
        options = list(slot.options.select_related("item"))
        if any(o.weight != 1 for o in options):
            return None
        shape.append(frozenset((o.item.name.lower(), o.qty_min, o.qty_max) for o in options))
    return shape


def _new_shape() -> dict[str, list[frozenset]]:
    return {
        name: _shape([[(n, lo, hi) for n, lo, hi, _v, _s in slot_options(slot)] for slot in slots])
        for name, slots in PACKS.items()
    }


class Command(BaseCommand):
    help = (
        "Rebuild the seven packs with the SRD 5.2.1 contents, but only when the slots "
        "still equal the old seeded slots. Set the Bell to 1 GP when it is still 1 SP. "
        "Dry run by default; --apply writes."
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
            self.stdout.write(f"Fixing SRD pack contents for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))
            with transaction.atomic():
                counts = self._fix_bell(club)
                counts.update(self._fix_packs(club))
                if apply:
                    record_catch_up(club, COMMAND_NAME)
                else:
                    transaction.set_rollback(True)
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))
            for label, value in counts.items():
                self.stdout.write(f"  {label}: {value}")

    def _fix_bell(self, club) -> dict[str, int]:
        counts = {"Bell price fixed": 0, "Bell price kept": 0}
        bells = list(Item.objects.filter(club=club, name__iexact="Bell", retired=False))
        if len(bells) != 1:
            self.stdout.write(f'  "Bell": {len(bells)} active items, skipping')
            return counts
        bell = bells[0]
        if bell.value_cp == OLD_BELL_CP:
            bell.value_cp = NEW_BELL_CP
            bell.save(update_fields=["value_cp"])
            counts["Bell price fixed"] = 1
        else:
            counts["Bell price kept"] = 1
        return counts

    def _blocker(self, club, contents) -> str | None:
        """Return why the new contents cannot go onto this club's items, or None."""
        for slot in contents:
            for name, *_rest in slot_options(slot):
                existing = (
                    Item.objects.filter(club=club, name__iexact=name)
                    .order_by("retired", "pk")
                    .first()
                )
                if existing is None:
                    continue
                if existing.retired:
                    return f'"{name}" is retired'
                gear = GEAR_BY_NAME.get(name.lower())
                if gear is not None and gear.unit_name and not existing.is_stacked:
                    return f'"{name}" is not a stacked item'
        return None

    def _fix_packs(self, club) -> dict[str, int]:
        counts = {"Packs rebuilt": 0, "Packs kept": 0}
        new_shapes = _new_shape()
        for pack_name, contents in PACKS.items():
            packs = list(Item.objects.filter(club=club, name__iexact=pack_name, retired=False))
            if len(packs) != 1:
                self.stdout.write(f'  "{pack_name}": {len(packs)} active items, skipping')
                continue
            pack = packs[0]
            current = _current_shape(pack)
            if current is None:
                reason = "a slot was edited"
            elif not current:
                reason = "no slots; run seed_pack_containers"
            elif current == new_shapes[pack_name]:
                reason = "already current"
            elif current != _shape(OLD_PACKS[pack_name]):
                reason = "slots changed by the club"
            else:
                reason = self._blocker(club, contents)
            if reason:
                counts["Packs kept"] += 1
                self.stdout.write(f'  "{pack_name}": kept ({reason})')
                continue
            pack.slots.all().delete()
            build_pack_slots(club, pack, contents)
            validate_container_config(pack)
            counts["Packs rebuilt"] += 1
            self.stdout.write(f'  "{pack_name}": rebuilt')
        return counts

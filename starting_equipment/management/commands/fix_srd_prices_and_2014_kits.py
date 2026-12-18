"""Bring existing clubs up to date with the SRD prices and the SRD-only 2014 kits.

Dry run by default: the whole run executes in one transaction and is rolled back
unless ``--apply`` is given. Running it twice changes nothing.

Per club it:
1. Sets the SRD price on ten items (seven artisan's tools, Lyre, Dice, Playing
   Cards), but only when the item still holds the old seeded price. A price
   a club set stays.
2. On the "2014 D&D Default" template, deletes the lines of the 15 background
   kits that are not in SRD 5.1, but only when the lines still equal the old
   seeded lines. The coins stay.
3. Sets the Acolyte incense to 1 when the Acolyte lines still equal the old seed.
4. Sets the new template description when it still equals the old seeded text.

Items are never deleted. Run it after ``seed_rules_edition_templates``, which
makes the 2014 template.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from items.models import Item
from starting_equipment.models import StartingEquipmentBackgroundEntry, StartingEquipmentTemplate
from starting_equipment.seeding import (
    LEGACY_TEMPLATE_DESCRIPTION,
    LEGACY_TEMPLATE_NAME,
    REPLACED_PRICES_CP,
    SRD_PRICES_CP,
)

COMMAND_NAME = "fix_srd_prices_and_2014_kits"

OLD_LEGACY_TEMPLATE_DESCRIPTION = (
    "Holds the 2014 style starting kits, with weapon and armour choices and small coin "
    "amounts. Set it active to give these kits to new claims."
)

# The 2014 background kits as they were seeded before this fix, copied from
# starting_equipment/seeding.py at 7495ca1b. Each line is
# (item name, quantity, is_choice, choice_group), in id order. This is a literal
# on purpose: it must not follow later changes to the seed data.
OLD_BACKGROUND_KITS = {
    "Acolyte": [
        ("Amulet (Holy Symbol)", 1, False, ""),
        ("Prayer Book", 1, False, ""),
        ("Incense (5 sticks)", 5, False, ""),
        ("Vestments", 1, False, ""),
        ("Common Clothes", 1, False, ""),
    ],
    "Artisan": [
        ("Common Clothes", 1, False, ""),
        ("Woodcarver's Tools (Artisan's Tools)", 1, True, "tools"),
        ("Brewer's Supplies (Artisan's Tools)", 1, True, "tools"),
        ("Calligrapher's Supplies (Artisan's Tools)", 1, True, "tools"),
        ("Carpenter's Tools (Artisan's Tools)", 1, True, "tools"),
        ("Leatherworker's Tools (Artisan's Tools)", 1, True, "tools"),
        ("Mason's Tools (Artisan's Tools)", 1, True, "tools"),
        ("Potter's Tools (Artisan's Tools)", 1, True, "tools"),
        ("Smith's Tools (Artisan's Tools)", 1, True, "tools"),
        ("Tinker's Tools (Artisan's Tools)", 1, True, "tools"),
        ("Weaver's Tools (Artisan's Tools)", 1, True, "tools"),
    ],
    "Charlatan": [
        ("Fine Clothes", 1, False, ""),
        ("Disguise Kit", 1, False, ""),
        ("Forgery Kit", 1, False, ""),
    ],
    "Criminal": [
        ("Crowbar", 1, False, ""),
        ("Dark Common Clothes", 1, False, ""),
    ],
    "Entertainer": [
        ("Costume", 1, False, ""),
        ("Mirror", 1, False, ""),
        ("Lute (Musical Instrument)", 1, True, "instrument"),
        ("Flute (Musical Instrument)", 1, True, "instrument"),
        ("Lyre (Musical Instrument)", 1, True, "instrument"),
        ("Horn (Musical Instrument)", 1, True, "instrument"),
        ("Drum (Musical Instrument)", 1, True, "instrument"),
    ],
    "Farmer": [
        ("Carpenter's Tools (Artisan's Tools)", 1, False, ""),
        ("Common Clothes", 1, False, ""),
    ],
    "Guard": [
        ("Uniform", 1, False, ""),
        ("Horn (Musical Instrument)", 1, False, ""),
        ("Manacles", 1, False, ""),
        ("Common Clothes", 1, False, ""),
    ],
    "Guide": [
        ("Navigator's Tools", 1, False, ""),
        ("Walking Stick", 1, False, ""),
        ("Traveler's Clothes", 1, False, ""),
    ],
    "Hermit": [
        ("Herbalism Kit", 1, False, ""),
        ("Common Clothes", 1, False, ""),
    ],
    "Merchant": [
        ("Merchant's Scale", 1, False, ""),
        ("Fine Clothes", 1, False, ""),
    ],
    "Noble": [
        ("Fine Clothes", 1, False, ""),
        ("Signet Ring", 1, False, ""),
        ("Scroll of Pedigree", 1, False, ""),
    ],
    "Sage": [
        ("Ink Pen", 1, False, ""),
        ("Ink (1 oz)", 1, False, ""),
        ("Parchment (10 sheets)", 10, False, ""),
        ("Common Clothes", 1, False, ""),
    ],
    "Sailor": [
        ("Navigator's Tools", 1, False, ""),
        ("Common Clothes", 1, False, ""),
    ],
    "Scribe": [
        ("Calligrapher's Supplies (Artisan's Tools)", 1, False, ""),
        ("Fine Clothes", 1, False, ""),
    ],
    "Soldier": [
        ("Insignia of Rank", 1, False, ""),
        ("Common Clothes", 1, False, ""),
        ("Dice (Gaming Set)", 1, True, "gaming_set"),
        ("Playing Cards (Gaming Set)", 1, True, "gaming_set"),
        ("Dragonchess (Gaming Set)", 1, True, "gaming_set"),
    ],
    "Wayfarer": [
        ("Thieves' Tools", 1, False, ""),
        ("Common Clothes", 1, False, ""),
    ],
}

# The only Acolyte change: 5 x "Incense (5 sticks)" is 25 sticks, the SRD gives 5.
ACOLYTE_INCENSE = "Incense (5 sticks)"
ACOLYTE_NEW_QUANTITY = 1


class Command(BaseCommand):
    help = (
        "Set SRD prices on ten seeded items and remove the non-SRD 2014 background kits. "
        "Dry run by default; use --apply to write. Changes only rows that still hold "
        "the old seeded value."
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
            self.stdout.write(
                f"Fixing SRD prices and 2014 kits for club '{club.name}' ({club.slug})"
            )
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))
            with transaction.atomic():
                counts = self._fix_prices(club)
                counts.update(self._fix_kits(club))
                if apply:
                    record_catch_up(club, COMMAND_NAME)
                else:
                    transaction.set_rollback(True)
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))
            for label, value in counts.items():
                self.stdout.write(f"  {label}: {value}")

    def _fix_prices(self, club) -> dict[str, int]:
        counts = {"Prices fixed": 0, "Prices kept (club edit)": 0}
        for name, old_cp in sorted(REPLACED_PRICES_CP.items()):
            new_cp = SRD_PRICES_CP[name]
            items = list(Item.objects.filter(club=club, name=name))
            if not items:
                self.stdout.write(f'  "{name}": not in club, skipping')
                continue
            if len(items) > 1:
                self.stdout.write(f'  "{name}": {len(items)} items share this name, skipping')
                continue
            item = items[0]
            if item.retired:
                self.stdout.write(f'  "{name}": retired, skipping')
            elif item.value_cp == old_cp:
                item.value_cp = new_cp
                item.save(update_fields=["value_cp"])
                counts["Prices fixed"] += 1
                self.stdout.write(f'  "{name}": price {old_cp} -> {new_cp} cp')
            elif item.value_cp == new_cp:
                self.stdout.write(f'  "{name}": already done')
            else:
                counts["Prices kept (club edit)"] += 1
                self.stdout.write(f'  "{name}": price {item.value_cp} cp kept (club edit)')
        return counts

    def _fix_kits(self, club) -> dict[str, int]:
        counts = {"Kits emptied": 0, "Kits kept (club edit)": 0, "Acolyte fixed": 0}
        template = StartingEquipmentTemplate.objects.filter(
            club=club, name=LEGACY_TEMPLATE_NAME
        ).first()
        if template is None:
            self.stdout.write(f'  No "{LEGACY_TEMPLATE_NAME}" template, skipping kits')
            return counts

        entries = StartingEquipmentBackgroundEntry.objects.filter(template=template).select_related(
            "background_option"
        )
        for entry in entries:
            name = entry.background_option.name
            if name not in OLD_BACKGROUND_KITS:
                continue
            lines = list(entry.lines.select_related("item").order_by("id"))
            current = [(ln.item.name, ln.quantity, ln.is_choice, ln.choice_group) for ln in lines]
            if not current:
                self.stdout.write(f"  {name}: already done")
            elif name == "Acolyte":
                self._fix_acolyte(lines, current, counts)
            elif current == OLD_BACKGROUND_KITS[name]:
                entry.lines.all().delete()
                counts["Kits emptied"] += 1
                self.stdout.write(f"  {name}: removed {len(current)} lines")
            else:
                counts["Kits kept (club edit)"] += 1
                self.stdout.write(f"  {name}: lines kept (club edit)")

        if template.description == OLD_LEGACY_TEMPLATE_DESCRIPTION:
            template.description = LEGACY_TEMPLATE_DESCRIPTION
            template.save(update_fields=["description"])
            self.stdout.write("  Template description updated")
        return counts

    def _fix_acolyte(self, lines, current, counts) -> None:
        if current != OLD_BACKGROUND_KITS["Acolyte"]:
            self.stdout.write("  Acolyte: lines kept (club edit)")
            return
        for line in lines:
            if line.item.name == ACOLYTE_INCENSE:
                line.quantity = ACOLYTE_NEW_QUANTITY
                line.save(update_fields=["quantity"])
        counts["Acolyte fixed"] += 1
        self.stdout.write("  Acolyte: incense 5 -> 1")

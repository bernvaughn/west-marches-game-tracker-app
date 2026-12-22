"""Add the SRD 5.1 lines that the "2014 D&D Default" template missed.

Dry run by default: the whole run executes in one transaction and is rolled back
unless ``--apply`` is given. Running it twice changes nothing.

It appends these lines, but only when the entry's lines still equal the old seeded lines.
An edited entry is reported and kept:
- Warlock: a "simple_weapon" choice (Quarterstaff, Mace, Spear, Handaxe, Sickle).
- Ranger and Rogue: 1 Quiver.
- Acolyte: 1 Pouch.

Items are never deleted. Run it after ``seed_rules_edition_templates`` and
``fix_srd_prices_and_2014_kits``.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from items.models import Item
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
)
from starting_equipment.seeding import LEGACY_TEMPLATE_NAME, ensure_seed_items

COMMAND_NAME = "fix_srd_2014_kit_lines"

# The kit lines as they were seeded before this fix, copied from
# starting_equipment/seeding.py at 2718d513. Each line is
# (item name, quantity, is_choice, choice_group), in id order. These are literals on
# purpose: they must not follow later changes to the seed data.
OLD_WARLOCK = [
    ("Crossbow Bolts", 20, False, ""),
    ("Leather Armor", 1, False, ""),
    ("Dagger", 2, False, ""),
    ("Light Crossbow", 1, True, "ranged"),
    ("Quarterstaff", 1, True, "ranged"),
    ("Spear", 1, True, "ranged"),
    ("Handaxe", 1, True, "ranged"),
    ("Component Pouch", 1, True, "focus"),
    ("Crystal (Arcane Focus)", 1, True, "focus"),
    ("Orb (Arcane Focus)", 1, True, "focus"),
    ("Rod (Arcane Focus)", 1, True, "focus"),
    ("Staff (Arcane Focus)", 1, True, "focus"),
    ("Wand (Arcane Focus)", 1, True, "focus"),
    ("Scholar's Pack", 1, True, "pack"),
    ("Dungeoneer's Pack", 1, True, "pack"),
]
OLD_RANGER = [
    ("Longbow", 1, False, ""),
    ("Arrows", 20, False, ""),
    ("Scale Mail", 1, True, "armor"),
    ("Leather Armor", 1, True, "armor"),
    ("Shortsword", 2, True, "weapons"),
    ("Handaxe", 2, True, "weapons"),
    ("Spear", 2, True, "weapons"),
    ("Dungeoneer's Pack", 1, True, "pack"),
    ("Explorer's Pack", 1, True, "pack"),
]
OLD_ROGUE = [
    ("Arrows", 20, False, ""),
    ("Leather Armor", 1, False, ""),
    ("Dagger", 2, False, ""),
    ("Thieves' Tools", 1, False, ""),
    ("Rapier", 1, True, "weapon"),
    ("Shortsword", 1, True, "weapon"),
    ("Shortbow", 1, True, "ranged"),
    ("Shortsword", 1, True, "ranged"),
    ("Burglar's Pack", 1, True, "pack"),
    ("Dungeoneer's Pack", 1, True, "pack"),
    ("Explorer's Pack", 1, True, "pack"),
]
OLD_ACOLYTE = [
    ("Amulet (Holy Symbol)", 1, False, ""),
    ("Prayer Book", 1, False, ""),
    ("Incense (5 sticks)", 1, False, ""),
    ("Vestments", 1, False, ""),
    ("Common Clothes", 1, False, ""),
]

NEW_WARLOCK = [
    (name, 1, True, "simple_weapon")
    for name in ("Quarterstaff", "Mace", "Spear", "Handaxe", "Sickle")
]
NEW_QUIVER = [("Quiver", 1, False, "")]
NEW_POUCH = [("Pouch", 1, False, "")]

# (kind, entry name, old lines, new lines)
FIXES = [
    ("class", "Warlock", OLD_WARLOCK, NEW_WARLOCK),
    ("class", "Ranger", OLD_RANGER, NEW_QUIVER),
    ("class", "Rogue", OLD_ROGUE, NEW_QUIVER),
    ("background", "Acolyte", OLD_ACOLYTE, NEW_POUCH),
]


class Command(BaseCommand):
    help = (
        "Add the SRD 5.1 Warlock simple weapon, Ranger and Rogue Quiver and Acolyte Pouch to "
        "the 2014 template. Dry run by default; use --apply to write. Changes only entries "
        "that still hold the old seeded lines."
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
            self.stdout.write(f"Fixing 2014 kit lines for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))
            with transaction.atomic():
                ensure_seed_items(club)
                counts = self._fix_kits(club)
                if apply:
                    record_catch_up(club, COMMAND_NAME)
                else:
                    transaction.set_rollback(True)
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))
            for label, value in counts.items():
                self.stdout.write(f"  {label}: {value}")

    def _fix_kits(self, club) -> dict[str, int]:
        counts = {"Kits extended": 0, "Kits kept (club edit)": 0}
        for kind, name, old_lines, new_lines in FIXES:
            label = f"{LEGACY_TEMPLATE_NAME} / {name}"
            if kind == "class":
                entry = StartingEquipmentClassEntry.objects.filter(
                    template__club=club,
                    template__name=LEGACY_TEMPLATE_NAME,
                    class_option__name=name,
                ).first()
            else:
                entry = StartingEquipmentBackgroundEntry.objects.filter(
                    template__club=club,
                    template__name=LEGACY_TEMPLATE_NAME,
                    background_option__name=name,
                ).first()
            if entry is None:
                self.stdout.write(f"  {label}: no entry, skipping")
                continue
            lines = list(entry.lines.select_related("item").order_by("id"))
            current = [(ln.item.name, ln.quantity, ln.is_choice, ln.choice_group) for ln in lines]
            if current == old_lines:
                items = self._items_by_name(club, [ln[0] for ln in new_lines])
                if items is None:
                    counts["Kits kept (club edit)"] += 1
                    self.stdout.write(f"  {label}: kept (a new item is missing or ambiguous)")
                    continue
                for item, (_name, qty, is_choice, group) in zip(items, new_lines, strict=True):
                    self._create_line(kind, entry, item, qty, is_choice, group)
                counts["Kits extended"] += 1
                self.stdout.write(f"  {label}: added {len(items)} lines")
            elif current == old_lines + new_lines:
                self.stdout.write(f"  {label}: already done")
            else:
                counts["Kits kept (club edit)"] += 1
                self.stdout.write(f"  {label}: lines kept (club edit)")
        return counts

    @staticmethod
    def _create_line(kind, entry, item, quantity, is_choice, group):
        if kind == "class":
            StartingEquipmentClassLine.objects.create(
                class_entry=entry,
                item=item,
                quantity=quantity,
                is_choice=is_choice,
                choice_group=group,
            )
        else:
            StartingEquipmentBackgroundLine.objects.create(
                background_entry=entry,
                item=item,
                quantity=quantity,
                is_choice=is_choice,
                choice_group=group,
            )

    @staticmethod
    def _items_by_name(club, names) -> list[Item] | None:
        found = []
        for name in names:
            matches = list(Item.objects.filter(club=club, name=name, retired=False))
            if len(matches) != 1:
                return None
            found.append(matches[0])
        return found

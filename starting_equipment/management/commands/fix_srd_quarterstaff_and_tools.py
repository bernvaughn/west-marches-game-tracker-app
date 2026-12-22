"""Bring existing clubs up to date with the SRD Quarterstaff price and tool lists.

Dry run by default: the whole run executes in one transaction and is rolled back
unless ``--apply`` is given. Running it twice changes nothing.

Per club it:
1. Sets the Quarterstaff price to 2 SP (20 cp), but only while it still holds the old
   seeded 200 cp. A price a club set stays.
2. Creates the 13 SRD tools and instruments that were missing (``ensure_seed_items``).
3. Appends the new lines to the Bard and Monk entries of "2024 D&D Default" and the Bard
   entry of "2014 D&D Default", but only when the entry's lines still equal the old
   seeded lines. An edited entry is reported and kept.

Items are never deleted. Run it after ``seed_rules_edition_templates``.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from items.models import Item
from starting_equipment.models import (
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
)
from starting_equipment.seeding import (
    DEFAULT_TEMPLATE_NAME,
    LEGACY_TEMPLATE_NAME,
    ensure_seed_items,
)

COMMAND_NAME = "fix_srd_quarterstaff_and_tools"

OLD_QUARTERSTAFF_CP = 200
NEW_QUARTERSTAFF_CP = 20

# The kit lines as they were seeded before this fix, copied from
# starting_equipment/kits_2024_classes.py and seeding.py at a127537b. Each line is
# (item name, quantity, is_choice, choice_group), in id order. These are literals on
# purpose: they must not follow later changes to the seed data.
OLD_BARD_2024 = [
    ("Leather Armor", 1, False, ""),
    ("Dagger", 2, False, ""),
    ("Entertainer's Pack", 1, False, ""),
    ("Lute (Musical Instrument)", 1, True, "instrument"),
    ("Flute (Musical Instrument)", 1, True, "instrument"),
    ("Lyre (Musical Instrument)", 1, True, "instrument"),
    ("Horn (Musical Instrument)", 1, True, "instrument"),
    ("Drum (Musical Instrument)", 1, True, "instrument"),
]

OLD_MONK_2024 = [
    ("Spear", 1, False, ""),
    ("Dagger", 5, False, ""),
    ("Explorer's Pack", 1, False, ""),
    ("Woodcarver's Tools (Artisan's Tools)", 1, True, "tools_or_instrument"),
    ("Brewer's Supplies (Artisan's Tools)", 1, True, "tools_or_instrument"),
    ("Calligrapher's Supplies (Artisan's Tools)", 1, True, "tools_or_instrument"),
    ("Carpenter's Tools (Artisan's Tools)", 1, True, "tools_or_instrument"),
    ("Leatherworker's Tools (Artisan's Tools)", 1, True, "tools_or_instrument"),
    ("Mason's Tools (Artisan's Tools)", 1, True, "tools_or_instrument"),
    ("Potter's Tools (Artisan's Tools)", 1, True, "tools_or_instrument"),
    ("Smith's Tools (Artisan's Tools)", 1, True, "tools_or_instrument"),
    ("Tinker's Tools (Artisan's Tools)", 1, True, "tools_or_instrument"),
    ("Weaver's Tools (Artisan's Tools)", 1, True, "tools_or_instrument"),
    ("Lute (Musical Instrument)", 1, True, "tools_or_instrument"),
    ("Flute (Musical Instrument)", 1, True, "tools_or_instrument"),
    ("Lyre (Musical Instrument)", 1, True, "tools_or_instrument"),
    ("Horn (Musical Instrument)", 1, True, "tools_or_instrument"),
    ("Drum (Musical Instrument)", 1, True, "tools_or_instrument"),
]

OLD_BARD_2014 = [
    ("Leather Armor", 1, False, ""),
    ("Dagger", 1, False, ""),
    ("Rapier", 1, True, "weapon"),
    ("Longsword", 1, True, "weapon"),
    ("Mace", 1, True, "weapon"),
    ("Spear", 1, True, "weapon"),
    ("Diplomat's Pack", 1, True, "pack"),
    ("Entertainer's Pack", 1, True, "pack"),
    ("Lute (Musical Instrument)", 1, True, "instrument"),
    ("Flute (Musical Instrument)", 1, True, "instrument"),
    ("Lyre (Musical Instrument)", 1, True, "instrument"),
    ("Horn (Musical Instrument)", 1, True, "instrument"),
]

NEW_INSTRUMENTS = [
    "Bagpipes (Musical Instrument)",
    "Dulcimer (Musical Instrument)",
    "Pan Flute (Musical Instrument)",
    "Shawm (Musical Instrument)",
    "Viol (Musical Instrument)",
]
NEW_TOOLS = [
    "Alchemist's Supplies (Artisan's Tools)",
    "Cartographer's Tools (Artisan's Tools)",
    "Cobbler's Tools (Artisan's Tools)",
    "Cook's Utensils (Artisan's Tools)",
    "Glassblower's Tools (Artisan's Tools)",
    "Jeweler's Tools (Artisan's Tools)",
    "Painter's Supplies (Artisan's Tools)",
]

DRUM = "Drum (Musical Instrument)"

# (template name, class name, old lines, names of the lines to append, choice group)
KIT_FIXES = [
    (DEFAULT_TEMPLATE_NAME, "Bard", OLD_BARD_2024, NEW_INSTRUMENTS, "instrument"),
    (
        DEFAULT_TEMPLATE_NAME,
        "Monk",
        OLD_MONK_2024,
        NEW_TOOLS + NEW_INSTRUMENTS,
        "tools_or_instrument",
    ),
    (LEGACY_TEMPLATE_NAME, "Bard", OLD_BARD_2014, [DRUM, *NEW_INSTRUMENTS], "instrument"),
]


class Command(BaseCommand):
    help = (
        "Set the SRD Quarterstaff price, add 13 SRD tools and instruments, and append them to "
        "the Bard and Monk kit choices. Dry run by default; use --apply to write. Changes only "
        "rows that still hold the old seeded value."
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
            self.stdout.write(f"Fixing Quarterstaff and tools for club '{club.name}' ({club.slug})")
            if not apply:
                self.stdout.write(self.style.WARNING("DRY RUN - changes will be rolled back"))
            with transaction.atomic():
                counts = self._fix_quarterstaff(club)
                created, _packs = ensure_seed_items(club)
                counts["Items created"] = created
                counts.update(self._fix_kits(club))
                if apply:
                    record_catch_up(club, COMMAND_NAME)
                else:
                    transaction.set_rollback(True)
            self.stdout.write(self.style.SUCCESS("Done." if apply else "Dry run done."))
            for label, value in counts.items():
                self.stdout.write(f"  {label}: {value}")

    def _fix_quarterstaff(self, club) -> dict[str, int]:
        counts = {"Quarterstaff fixed": 0, "Quarterstaff kept (club edit)": 0}
        items = list(Item.objects.filter(club=club, name="Quarterstaff"))
        if len(items) != 1:
            self.stdout.write(f'  "Quarterstaff": {len(items)} items with this name, skipping')
            return counts
        item = items[0]
        if item.retired:
            self.stdout.write('  "Quarterstaff": retired, skipping')
        elif item.value_cp == OLD_QUARTERSTAFF_CP:
            item.value_cp = NEW_QUARTERSTAFF_CP
            item.save(update_fields=["value_cp"])
            counts["Quarterstaff fixed"] += 1
            self.stdout.write(
                f'  "Quarterstaff": price {OLD_QUARTERSTAFF_CP} -> {NEW_QUARTERSTAFF_CP} cp'
            )
        elif item.value_cp == NEW_QUARTERSTAFF_CP:
            self.stdout.write('  "Quarterstaff": already done')
        else:
            counts["Quarterstaff kept (club edit)"] += 1
            self.stdout.write(f'  "Quarterstaff": price {item.value_cp} cp kept (club edit)')
        return counts

    def _fix_kits(self, club) -> dict[str, int]:
        counts = {"Kits extended": 0, "Kits kept (club edit)": 0}
        for template_name, class_name, old_lines, new_names, group in KIT_FIXES:
            label = f"{template_name} / {class_name}"
            entry = StartingEquipmentClassEntry.objects.filter(
                template__club=club,
                template__name=template_name,
                class_option__name=class_name,
            ).first()
            if entry is None:
                self.stdout.write(f"  {label}: no entry, skipping")
                continue
            lines = list(entry.lines.select_related("item").order_by("id"))
            current = [(ln.item.name, ln.quantity, ln.is_choice, ln.choice_group) for ln in lines]
            if current == old_lines:
                items = self._items_by_name(club, new_names)
                if items is None:
                    counts["Kits kept (club edit)"] += 1
                    self.stdout.write(f"  {label}: kept (a new item is missing or ambiguous)")
                    continue
                for item in items:
                    StartingEquipmentClassLine.objects.create(
                        class_entry=entry,
                        item=item,
                        quantity=1,
                        is_choice=True,
                        choice_group=group,
                    )
                counts["Kits extended"] += 1
                self.stdout.write(f"  {label}: added {len(items)} lines")
            elif current[: len(old_lines)] == old_lines and len(current) == len(old_lines) + len(
                new_names
            ):
                self.stdout.write(f"  {label}: already done")
            else:
                counts["Kits kept (club edit)"] += 1
                self.stdout.write(f"  {label}: lines kept (club edit)")
        return counts

    @staticmethod
    def _items_by_name(club, names) -> list[Item] | None:
        found = []
        for name in names:
            matches = list(Item.objects.filter(club=club, name=name, retired=False))
            if len(matches) != 1:
                return None
            found.append(matches[0])
        return found

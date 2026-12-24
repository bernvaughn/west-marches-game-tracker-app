"""Give the 2014 Fighter, Paladin, Cleric, Sorcerer, Warlock and Rogue kits, and the 2024
Fighter kit, the full SRD options.

Dry run by default: the whole run executes in one transaction and is rolled back
unless ``--apply`` is given. Running it twice changes nothing.

A kit choice option may now hold several lines. This command rewrites an entry from the
seed data, but only when its lines still equal the old seeded lines. An edited entry is
reported and kept. The 2024 Fighter entry coins move onto its kit lines.

Run it after ``fix_srd_2014_kit_lines``.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Club
from core.catch_up import record_catch_up
from starting_equipment.kits_2024_classes import CLASS_EQUIPMENT_2024
from starting_equipment.models import StartingEquipmentClassEntry, StartingEquipmentClassLine
from starting_equipment.seeding import (
    CLASS_EQUIPMENT,
    DEFAULT_TEMPLATE_NAME,
    LEGACY_TEMPLATE_NAME,
    _sync_lines,
    ensure_seed_items,
    kit_line_tuples,
)

COMMAND_NAME = "fix_srd_kit_options"

# The kit lines as they were seeded before this change (after fix_srd_2014_kit_lines),
# copied from starting_equipment/seeding.py and kits_2024_classes.py at 6c09716d.
# Each line is (item name, quantity, is_choice, choice_group, choice_option, coins_cp), in
# id order. These are literals on purpose: they must not follow later changes to the seed data.


def _fixed(name, qty=1):
    return (name, qty, False, "", "", 0)


def _opt(name, group, qty=1):
    return (name, qty, True, group, "", 0)


_MARTIAL = ["Longsword", "Battleaxe", "Warhammer", "Greatsword"]
_ARCANE = [
    "Component Pouch",
    "Crystal (Arcane Focus)",
    "Orb (Arcane Focus)",
    "Rod (Arcane Focus)",
    "Staff (Arcane Focus)",
    "Wand (Arcane Focus)",
]

OLD_2014 = {
    "Cleric": [
        _fixed("Crossbow Bolts", 20),
        _fixed("Shield"),
        _fixed("Amulet (Holy Symbol)"),
        _opt("Mace", "melee_weapon"),
        _opt("Warhammer", "melee_weapon"),
        _opt("Scale Mail", "armor"),
        _opt("Leather Armor", "armor"),
        _opt("Chain Mail", "armor"),
        _opt("Light Crossbow", "ranged"),
        _opt("Shortbow", "ranged"),
        _opt("Handaxe", "ranged"),
        _opt("Javelin", "ranged"),
        _opt("Priest's Pack", "pack"),
        _opt("Explorer's Pack", "pack"),
    ],
    "Fighter": [
        _fixed("Shield"),
        _fixed("Crossbow Bolts", 20),
        _opt("Chain Mail", "armor"),
        _opt("Leather Armor", "armor"),
        *(_opt(n, "weapons") for n in _MARTIAL),
        _opt("Light Crossbow", "ranged"),
        _opt("Handaxe", "ranged", 2),
        _opt("Dungeoneer's Pack", "pack"),
        _opt("Explorer's Pack", "pack"),
    ],
    "Paladin": [
        _fixed("Shield"),
        _fixed("Chain Mail"),
        _fixed("Amulet (Holy Symbol)"),
        *(_opt(n, "weapons") for n in _MARTIAL),
        _opt("Javelin", "ranged", 5),
        _opt("Spear", "ranged"),
        _opt("Mace", "ranged"),
        _opt("Handaxe", "ranged"),
        _opt("Priest's Pack", "pack"),
        _opt("Explorer's Pack", "pack"),
    ],
    "Rogue": [
        _fixed("Arrows", 20),
        _fixed("Leather Armor"),
        _fixed("Dagger", 2),
        _fixed("Thieves' Tools"),
        _opt("Rapier", "weapon"),
        _opt("Shortsword", "weapon"),
        _opt("Shortbow", "ranged"),
        _opt("Shortsword", "ranged"),
        _opt("Burglar's Pack", "pack"),
        _opt("Dungeoneer's Pack", "pack"),
        _opt("Explorer's Pack", "pack"),
        _fixed("Quiver"),
    ],
    "Sorcerer": [
        _fixed("Crossbow Bolts", 20),
        _fixed("Dagger", 2),
        _opt("Light Crossbow", "ranged"),
        _opt("Quarterstaff", "ranged"),
        _opt("Spear", "ranged"),
        _opt("Handaxe", "ranged"),
        *(_opt(n, "focus") for n in _ARCANE),
        *(_opt(n, "pack") for n in ("Dungeoneer's Pack", "Explorer's Pack")),
    ],
    "Warlock": [
        _fixed("Crossbow Bolts", 20),
        _fixed("Leather Armor"),
        _fixed("Dagger", 2),
        _opt("Light Crossbow", "ranged"),
        _opt("Quarterstaff", "ranged"),
        _opt("Spear", "ranged"),
        _opt("Handaxe", "ranged"),
        *(_opt(n, "focus") for n in _ARCANE),
        _opt("Scholar's Pack", "pack"),
        _opt("Dungeoneer's Pack", "pack"),
        *(_opt(n, "simple_weapon") for n in ("Quarterstaff", "Mace", "Spear", "Handaxe", "Sickle")),
    ],
}

OLD_2024_FIGHTER = [
    _fixed("Chain Mail"),
    _fixed("Greatsword"),
    _fixed("Flail"),
    _fixed("Javelin", 8),
    _fixed("Dungeoneer's Pack"),
]
OLD_2024_FIGHTER_COINS_CP = 400

# (template name, class name, old lines, seed data, old entry coins)
FIXES = [
    *(
        (LEGACY_TEMPLATE_NAME, name, old, CLASS_EQUIPMENT[name], None)
        for name, old in OLD_2014.items()
    ),
    (
        DEFAULT_TEMPLATE_NAME,
        "Fighter",
        OLD_2024_FIGHTER,
        CLASS_EQUIPMENT_2024["Fighter"],
        OLD_2024_FIGHTER_COINS_CP,
    ),
]


class Command(BaseCommand):
    help = (
        "Give the 2014 Fighter, Paladin, Cleric, Sorcerer, Warlock and Rogue kits and the "
        "2024 Fighter kit the full SRD options. Dry run by default; use --apply to write. "
        "Changes only entries that still hold the old seeded lines."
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
            self.stdout.write(f"Fixing kit options for club '{club.name}' ({club.slug})")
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
        counts = {"Kits rewritten": 0, "Kits kept (club edit)": 0}
        for template_name, name, old_lines, data, old_coins in FIXES:
            label = f"{template_name} / {name}"
            entry = StartingEquipmentClassEntry.objects.filter(
                template__club=club,
                template__name=template_name,
                class_option__name=name,
            ).first()
            if entry is None:
                self.stdout.write(f"  {label}: no entry, skipping")
                continue
            lines = list(entry.lines.select_related("item").order_by("id"))
            current = [
                (ln.item.name, ln.quantity, ln.is_choice, ln.choice_group, ln.choice_option)
                + (ln.coins_cp,)
                for ln in lines
            ]
            if current == old_lines and (old_coins is None or entry.coins_cp == old_coins):
                _sync_lines(StartingEquipmentClassLine, "class_entry", entry, data)
                if entry.coins_cp != data["coins_cp"]:
                    entry.coins_cp = data["coins_cp"]
                    entry.save(update_fields=["coins_cp"])
                counts["Kits rewritten"] += 1
                self.stdout.write(f"  {label}: rewritten")
            elif current == kit_line_tuples(data):
                self.stdout.write(f"  {label}: already done")
            else:
                counts["Kits kept (club edit)"] += 1
                self.stdout.write(f"  {label}: lines kept (club edit)")
        return counts

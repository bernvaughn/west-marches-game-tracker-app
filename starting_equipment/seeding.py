"""Service for seeding default starting equipment templates.

This module contains the data constants and the seeding logic extracted from
the `seed_starting_equipment` management command, so it can be called
programmatically (e.g., during club creation).
"""

from dataclasses import dataclass

from django.db import transaction

from accounts.models import Club
from character_options.models import Background, CharacterClass
from character_options.services import seed_default_options
from items.models import Item
from items.pack_seeding import PackSeedingError, seed_pack_containers
from items.seed_coin_range import coin_range_fields
from items.seed_weights import STACKED_SEED_WEIGHTS, STARTING_EQUIPMENT_WEIGHTS
from starting_equipment.coin_bags import COIN_BAGS, bag_for_level
from starting_equipment.kits_2024_backgrounds import (
    BACKGROUND_EQUIPMENT_2024,
    BACKGROUNDS_WITHOUT_SRD_KIT,
)
from starting_equipment.kits_2024_classes import CLASS_EQUIPMENT_2024, NEW_INSTRUMENT_LINES
from starting_equipment.magic import DMG_MAGIC_TABLE
from starting_equipment.models import (
    MagicEntitlement,
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentLevelCoins,
    StartingEquipmentTemplate,
)

# SRD weights (lb) for starting-equipment items that have a listed weight.
# Defined in items/seed_weights.py (shared with items/pack_seeding.py) and
# imported above so existing imports keep working. Values match shops/gear.py
# for overlapping names. Weight is per unit for stacked items
# (Arrows, Crossbow Bolts). Seeded items with no SRD weight stay blank and are
# named in items/seed_weights.NO_SRD_WEIGHT with a short reason.

# Stacked ammunition items shared with the General Store gear list.
# Each entry: name -> (value_cp, symbol, rarity, magic_type, unit_name, value_units)
# These match shops/gear.py GENERAL_STORE_GEAR exactly.
STACKED_AMMO_SPECS = {
    "Arrows": (100, "🏹", "trivial", "", "arrow", 20),
    "Crossbow Bolts": (100, "🏹", "trivial", "", "bolt", 20),
    "Firearm Bullets": (300, "⚪", "trivial", "", "bullet", 10),
    "Sling Bullets": (4, "⚪", "trivial", "", "bullet", 20),
    "Needles": (100, "📌", "trivial", "", "needle", 50),
}

# Coin ranges for starting equipment items (name -> {coins_min_cp, coins_max_cp, coins_round_cp}).
# Seeded coin bags are added directly in _create_items from COIN_BAGS, not through this dict.
ITEM_COIN_RANGES: dict[str, dict] = {}

# 2014 style class starting equipment. Seeded into "2014 D&D Default".
# The 2024 kits are in kits_2024_classes.py.
# Each item tuple: (name, value_cp, symbol, rarity, magic_type, quantity, is_choice, choice_group)
#
# Modelling rules for choice groups:
# - Each "X or Y" in the PHB is one choice group. Every option in it is an
#   is_choice=True line with the same choice_group slug (<=50 chars, unique per entry).
# - The DEFAULT option (the "X") is the FIRST line of its group. A claim grants every
#   fixed line plus the first line of each group. The default is never also a fixed line.
# - An option holds one or more lines. The group field of a line may read "group/option",
#   for example "armor/leather". Lines with the same group and option form one option, and a
#   claim grants every line of the chosen option. A plain "armor" is a one-line option.
#   The first line of the group starts the default option.
# - "A martial weapon and a shield, or two martial weapons" is two one-line groups:
#   a martial weapon, then a shield or a second martial weapon.
# - "any martial/simple weapon" is a short curated list of named catalogue items.
# - Pack choices list the real packs by name; Entertainer's Pack enters the catalogue here.
# - An item may sit in two groups of one entry (Rogue Shortsword), but never in a group
#   and as a fixed line of the same entry.
#
# Ammunition items use stacked catalogue items (Arrows, Crossbow Bolts) with quantity
# in UNITS (e.g., 20 arrows), not as separate plain items. The value_cp and symbol
# match the gear list; the item's value_units defines the bundle size.
CLASS_EQUIPMENT = {
    "Barbarian": {
        "coins_cp": 200,  # 2d4 × 10 gp average = 50 gp = 5000 cp, but 2024 uses fixed
        "items": [
            ("Explorer's Pack", 1000, "🎒", "standard", "", 1, False, ""),
            ("Javelin", 50, "🏹", "standard", "", 4, False, ""),
            # weapon: Greataxe OR any martial melee weapon
            ("Greataxe", 3000, "🪓", "standard", "", 1, True, "weapon"),
            ("Battleaxe", 1000, "🪓", "standard", "", 1, True, "weapon"),
            ("Longsword", 1500, "🗡️", "fine", "", 1, True, "weapon"),
            ("Warhammer", 1500, "⚔️", "standard", "", 1, True, "weapon"),
            # simple_weapon: Two handaxes OR any simple weapon
            ("Handaxe", 500, "🪓", "standard", "", 2, True, "simple_weapon"),
            ("Mace", 500, "⚔️", "standard", "", 1, True, "simple_weapon"),
            ("Spear", 100, "🏹", "standard", "", 1, True, "simple_weapon"),
            ("Quarterstaff", 20, "🪄", "standard", "", 1, True, "simple_weapon"),
        ],
    },
    "Bard": {
        "coins_cp": 1000,  # 5d4 × 10 gp average = 125 gp
        "items": [
            ("Leather Armor", 1000, "🧥", "standard", "", 1, False, ""),
            ("Dagger", 200, "🗡️", "standard", "", 1, False, ""),
            # weapon: Rapier OR longsword OR any simple weapon
            ("Rapier", 2500, "🗡️", "fine", "", 1, True, "weapon"),
            ("Longsword", 1500, "🗡️", "fine", "", 1, True, "weapon"),
            ("Mace", 500, "⚔️", "standard", "", 1, True, "weapon"),
            ("Spear", 100, "🏹", "standard", "", 1, True, "weapon"),
            # pack: Diplomat's pack OR entertainer's pack
            ("Diplomat's Pack", 3900, "🎒", "standard", "", 1, True, "pack"),
            ("Entertainer's Pack", 4000, "🎒", "standard", "", 1, True, "pack"),
            # instrument: Lute OR any musical instrument
            ("Lute (Musical Instrument)", 3500, "🎵", "standard", "", 1, True, "instrument"),
            ("Flute (Musical Instrument)", 200, "🎵", "standard", "", 1, True, "instrument"),
            ("Lyre (Musical Instrument)", 3000, "🎵", "standard", "", 1, True, "instrument"),
            ("Horn (Musical Instrument)", 300, "📯", "standard", "", 1, True, "instrument"),
            ("Drum (Musical Instrument)", 600, "🥁", "standard", "", 1, True, "instrument"),
            *NEW_INSTRUMENT_LINES,
        ],
    },
    "Cleric": {
        "coins_cp": 500,  # 5d4 × 10 gp
        "items": [
            ("Shield", 1000, "🛡️", "standard", "", 1, False, ""),
            ("Amulet (Holy Symbol)", 500, "✝️", "standard", "", 1, False, ""),
            # melee_weapon: Mace OR warhammer
            ("Mace", 500, "⚔️", "standard", "", 1, True, "melee_weapon"),
            ("Warhammer", 1500, "⚔️", "standard", "", 1, True, "melee_weapon"),
            # armor: Scale mail OR leather armor OR chain mail
            ("Scale Mail", 5000, "🛡️", "standard", "", 1, True, "armor"),
            ("Leather Armor", 1000, "🧥", "standard", "", 1, True, "armor"),
            ("Chain Mail", 7500, "🛡️", "standard", "", 1, True, "armor"),
            # ranged: Light crossbow + 20 bolts OR any simple weapon
            ("Light Crossbow", 2500, "🏹", "standard", "", 1, True, "ranged/crossbow"),
            ("Crossbow Bolts", 100, "🏹", "trivial", "", 20, True, "ranged/crossbow"),
            ("Shortbow", 2500, "🏹", "fine", "", 1, True, "ranged"),
            ("Handaxe", 500, "🪓", "standard", "", 1, True, "ranged"),
            ("Javelin", 50, "🏹", "standard", "", 1, True, "ranged"),
            # pack: Priest's pack OR explorer's pack
            ("Priest's Pack", 3300, "🎒", "standard", "", 1, True, "pack"),
            ("Explorer's Pack", 1000, "🎒", "standard", "", 1, True, "pack"),
        ],
    },
    "Druid": {
        "coins_cp": 200,  # 2d4 × 10 gp
        "items": [
            ("Leather Armor", 1000, "🧥", "standard", "", 1, False, ""),
            ("Explorer's Pack", 1000, "🎒", "standard", "", 1, False, ""),
            ("Staff (Druidic Focus)", 500, "🪄", "standard", "", 1, False, ""),
            # shield_or_weapon: Wooden shield OR any simple weapon
            ("Wooden Shield", 1000, "🛡️", "standard", "", 1, True, "shield_or_weapon"),
            ("Quarterstaff", 20, "🪄", "standard", "", 1, True, "shield_or_weapon"),
            ("Spear", 100, "🏹", "standard", "", 1, True, "shield_or_weapon"),
            ("Club", 10, "⚔️", "standard", "", 1, True, "shield_or_weapon"),
            # melee: Scimitar OR any simple melee weapon
            ("Scimitar", 2500, "🗡️", "fine", "", 1, True, "melee"),
            ("Sickle", 100, "🔪", "standard", "", 1, True, "melee"),
            ("Dagger", 200, "🗡️", "standard", "", 1, True, "melee"),
            ("Handaxe", 500, "🪓", "standard", "", 1, True, "melee"),
        ],
    },
    "Fighter": {
        "coins_cp": 500,  # 5d4 × 10 gp
        "items": [
            # armor: Chain mail OR leather armor + longbow + 20 arrows
            ("Chain Mail", 7500, "🛡️", "standard", "", 1, True, "armor"),
            ("Leather Armor", 1000, "🧥", "standard", "", 1, True, "armor/leather"),
            ("Longbow", 5000, "🏹", "fine", "", 1, True, "armor/leather"),
            ("Arrows", 100, "🏹", "trivial", "", 20, True, "armor/leather"),
            # weapons + shield_or_weapon: a martial weapon and a shield, or two martial weapons
            ("Longsword", 1500, "🗡️", "fine", "", 1, True, "weapons"),
            ("Battleaxe", 1000, "🪓", "standard", "", 1, True, "weapons"),
            ("Warhammer", 1500, "⚔️", "standard", "", 1, True, "weapons"),
            ("Greatsword", 5000, "🗡️", "fine", "", 1, True, "weapons"),
            ("Shield", 1000, "🛡️", "standard", "", 1, True, "shield_or_weapon"),
            ("Longsword", 1500, "🗡️", "fine", "", 1, True, "shield_or_weapon"),
            ("Battleaxe", 1000, "🪓", "standard", "", 1, True, "shield_or_weapon"),
            ("Warhammer", 1500, "⚔️", "standard", "", 1, True, "shield_or_weapon"),
            ("Greatsword", 5000, "🗡️", "fine", "", 1, True, "shield_or_weapon"),
            # ranged: Light crossbow + 20 bolts OR two handaxes
            ("Light Crossbow", 2500, "🏹", "standard", "", 1, True, "ranged/crossbow"),
            ("Crossbow Bolts", 100, "🏹", "trivial", "", 20, True, "ranged/crossbow"),
            ("Handaxe", 500, "🪓", "standard", "", 2, True, "ranged"),
            # pack: Dungeoneer's pack OR explorer's pack
            ("Dungeoneer's Pack", 1200, "🎒", "standard", "", 1, True, "pack"),
            ("Explorer's Pack", 1000, "🎒", "standard", "", 1, True, "pack"),
        ],
    },
    "Monk": {
        "coins_cp": 50,  # 5d4 gp (not ×10)
        "items": [
            ("Dart", 5, "🏹", "trivial", "", 10, False, ""),
            # weapon: Shortsword OR any simple weapon
            ("Shortsword", 1000, "🗡️", "fine", "", 1, True, "weapon"),
            ("Spear", 100, "🏹", "standard", "", 1, True, "weapon"),
            ("Quarterstaff", 20, "🪄", "standard", "", 1, True, "weapon"),
            ("Handaxe", 500, "🪓", "standard", "", 1, True, "weapon"),
            # pack: Dungeoneer's pack OR explorer's pack
            ("Dungeoneer's Pack", 1200, "🎒", "standard", "", 1, True, "pack"),
            ("Explorer's Pack", 1000, "🎒", "standard", "", 1, True, "pack"),
        ],
    },
    "Paladin": {
        "coins_cp": 1500,  # 5d4 × 10 gp
        "items": [
            ("Chain Mail", 7500, "🛡️", "standard", "", 1, False, ""),
            ("Amulet (Holy Symbol)", 500, "✝️", "standard", "", 1, False, ""),
            # weapons + shield_or_weapon: a martial weapon and a shield, or two martial weapons
            ("Longsword", 1500, "🗡️", "fine", "", 1, True, "weapons"),
            ("Battleaxe", 1000, "🪓", "standard", "", 1, True, "weapons"),
            ("Warhammer", 1500, "⚔️", "standard", "", 1, True, "weapons"),
            ("Greatsword", 5000, "🗡️", "fine", "", 1, True, "weapons"),
            ("Shield", 1000, "🛡️", "standard", "", 1, True, "shield_or_weapon"),
            ("Longsword", 1500, "🗡️", "fine", "", 1, True, "shield_or_weapon"),
            ("Battleaxe", 1000, "🪓", "standard", "", 1, True, "shield_or_weapon"),
            ("Warhammer", 1500, "⚔️", "standard", "", 1, True, "shield_or_weapon"),
            ("Greatsword", 5000, "🗡️", "fine", "", 1, True, "shield_or_weapon"),
            # ranged: Five javelins OR any simple melee weapon
            ("Javelin", 50, "🏹", "standard", "", 5, True, "ranged"),
            ("Spear", 100, "🏹", "standard", "", 1, True, "ranged"),
            ("Mace", 500, "⚔️", "standard", "", 1, True, "ranged"),
            ("Handaxe", 500, "🪓", "standard", "", 1, True, "ranged"),
            # pack: Priest's pack OR explorer's pack
            ("Priest's Pack", 3300, "🎒", "standard", "", 1, True, "pack"),
            ("Explorer's Pack", 1000, "🎒", "standard", "", 1, True, "pack"),
        ],
    },
    "Ranger": {
        "coins_cp": 1000,  # 5d4 × 10 gp
        "items": [
            ("Longbow", 5000, "🏹", "fine", "", 1, False, ""),
            ("Arrows", 100, "🏹", "trivial", "", 20, False, ""),
            # armor: Scale mail OR leather armor
            ("Scale Mail", 5000, "🛡️", "standard", "", 1, True, "armor"),
            ("Leather Armor", 1000, "🧥", "standard", "", 1, True, "armor"),
            # weapons: Two shortswords OR two simple melee weapons
            ("Shortsword", 1000, "🗡️", "fine", "", 2, True, "weapons"),
            ("Handaxe", 500, "🪓", "standard", "", 2, True, "weapons"),
            ("Spear", 100, "🏹", "standard", "", 2, True, "weapons"),
            # pack: Dungeoneer's pack OR explorer's pack
            ("Dungeoneer's Pack", 1200, "🎒", "standard", "", 1, True, "pack"),
            ("Explorer's Pack", 1000, "🎒", "standard", "", 1, True, "pack"),
            ("Quiver", 100, "🏹", "trivial", "", 1, False, ""),
        ],
    },
    "Rogue": {
        "coins_cp": 400,  # 4d4 × 10 gp
        "items": [
            ("Leather Armor", 1000, "🧥", "standard", "", 1, False, ""),
            ("Dagger", 200, "🗡️", "standard", "", 2, False, ""),
            ("Thieves' Tools", 2500, "🔧", "standard", "", 1, False, ""),
            # weapon: Rapier OR shortsword
            ("Rapier", 2500, "🗡️", "fine", "", 1, True, "weapon"),
            ("Shortsword", 1000, "🗡️", "fine", "", 1, True, "weapon"),
            # ranged: Shortbow + quiver of 20 arrows OR shortsword
            ("Shortbow", 2500, "🏹", "fine", "", 1, True, "ranged/shortbow"),
            ("Quiver", 100, "🏹", "trivial", "", 1, True, "ranged/shortbow"),
            ("Arrows", 100, "🏹", "trivial", "", 20, True, "ranged/shortbow"),
            ("Shortsword", 1000, "🗡️", "fine", "", 1, True, "ranged"),
            # pack: Burglar's pack OR dungeoneer's pack OR explorer's pack
            ("Burglar's Pack", 1600, "🎒", "standard", "", 1, True, "pack"),
            ("Dungeoneer's Pack", 1200, "🎒", "standard", "", 1, True, "pack"),
            ("Explorer's Pack", 1000, "🎒", "standard", "", 1, True, "pack"),
        ],
    },
    "Sorcerer": {
        "coins_cp": 300,  # 3d4 × 10 gp
        "items": [
            ("Dagger", 200, "🗡️", "standard", "", 2, False, ""),
            # ranged: Light crossbow + 20 bolts OR any simple weapon
            ("Light Crossbow", 2500, "🏹", "standard", "", 1, True, "ranged/crossbow"),
            ("Crossbow Bolts", 100, "🏹", "trivial", "", 20, True, "ranged/crossbow"),
            ("Quarterstaff", 20, "🪄", "standard", "", 1, True, "ranged"),
            ("Spear", 100, "🏹", "standard", "", 1, True, "ranged"),
            ("Handaxe", 500, "🪓", "standard", "", 1, True, "ranged"),
            # focus: Component pouch OR arcane focus
            ("Component Pouch", 2500, "💼", "standard", "", 1, True, "focus"),
            ("Crystal (Arcane Focus)", 1000, "💎", "standard", "", 1, True, "focus"),
            ("Orb (Arcane Focus)", 2000, "🔮", "standard", "", 1, True, "focus"),
            ("Rod (Arcane Focus)", 1000, "🪄", "standard", "", 1, True, "focus"),
            ("Staff (Arcane Focus)", 500, "🪄", "standard", "", 1, True, "focus"),
            ("Wand (Arcane Focus)", 1000, "🪄", "standard", "", 1, True, "focus"),
            # pack: Dungeoneer's pack OR explorer's pack
            ("Dungeoneer's Pack", 1200, "🎒", "standard", "", 1, True, "pack"),
            ("Explorer's Pack", 1000, "🎒", "standard", "", 1, True, "pack"),
        ],
    },
    "Warlock": {
        "coins_cp": 1000,  # 4d4 × 10 gp
        "items": [
            ("Leather Armor", 1000, "🧥", "standard", "", 1, False, ""),
            ("Dagger", 200, "🗡️", "standard", "", 2, False, ""),
            # ranged: Light crossbow + 20 bolts OR any simple weapon
            ("Light Crossbow", 2500, "🏹", "standard", "", 1, True, "ranged/crossbow"),
            ("Crossbow Bolts", 100, "🏹", "trivial", "", 20, True, "ranged/crossbow"),
            ("Quarterstaff", 20, "🪄", "standard", "", 1, True, "ranged"),
            ("Spear", 100, "🏹", "standard", "", 1, True, "ranged"),
            ("Handaxe", 500, "🪓", "standard", "", 1, True, "ranged"),
            # focus: Component pouch OR arcane focus
            ("Component Pouch", 2500, "💼", "standard", "", 1, True, "focus"),
            ("Crystal (Arcane Focus)", 1000, "💎", "standard", "", 1, True, "focus"),
            ("Orb (Arcane Focus)", 2000, "🔮", "standard", "", 1, True, "focus"),
            ("Rod (Arcane Focus)", 1000, "🪄", "standard", "", 1, True, "focus"),
            ("Staff (Arcane Focus)", 500, "🪄", "standard", "", 1, True, "focus"),
            ("Wand (Arcane Focus)", 1000, "🪄", "standard", "", 1, True, "focus"),
            # pack: Scholar's pack OR dungeoneer's pack
            ("Scholar's Pack", 4000, "🎒", "standard", "", 1, True, "pack"),
            ("Dungeoneer's Pack", 1200, "🎒", "standard", "", 1, True, "pack"),
            # simple_weapon: "Leather armor, any simple weapon, and two daggers"
            ("Quarterstaff", 20, "🪄", "standard", "", 1, True, "simple_weapon"),
            ("Mace", 500, "⚔️", "standard", "", 1, True, "simple_weapon"),
            ("Spear", 100, "🏹", "standard", "", 1, True, "simple_weapon"),
            ("Handaxe", 500, "🪓", "standard", "", 1, True, "simple_weapon"),
            ("Sickle", 100, "🔪", "standard", "", 1, True, "simple_weapon"),
        ],
    },
    "Wizard": {
        "coins_cp": 200,  # 4d4 × 10 gp
        "items": [
            ("Spellbook", 5000, "📖", "standard", "", 1, False, ""),
            # weapon: Quarterstaff OR dagger
            ("Quarterstaff", 20, "🪄", "standard", "", 1, True, "weapon"),
            ("Dagger", 200, "🗡️", "standard", "", 1, True, "weapon"),
            # focus: Component pouch OR arcane focus
            ("Component Pouch", 2500, "💼", "standard", "", 1, True, "focus"),
            ("Crystal (Arcane Focus)", 1000, "💎", "standard", "", 1, True, "focus"),
            ("Orb (Arcane Focus)", 2000, "🔮", "standard", "", 1, True, "focus"),
            ("Rod (Arcane Focus)", 1000, "🪄", "standard", "", 1, True, "focus"),
            ("Staff (Arcane Focus)", 500, "🪄", "standard", "", 1, True, "focus"),
            ("Wand (Arcane Focus)", 1000, "🪄", "standard", "", 1, True, "focus"),
            # pack: Scholar's pack OR explorer's pack
            ("Scholar's Pack", 4000, "🎒", "standard", "", 1, True, "pack"),
            ("Explorer's Pack", 1000, "🎒", "standard", "", 1, True, "pack"),
        ],
    },
}

# 2014 style background starting equipment. Seeded into "2014 D&D Default".
# The 2024 kits are in kits_2024_backgrounds.py.
# SRD 5.1 has one background, Acolyte, so only Acolyte has items. The other
# backgrounds give their coin amount and no items, like the 2024 backgrounds
# without an SRD kit.
BACKGROUND_EQUIPMENT = {
    "Acolyte": {
        "coins_cp": 1500,  # 15 gp
        "items": [
            ("Amulet (Holy Symbol)", 500, "✝️", "standard", "", 1, False, ""),
            ("Prayer Book", 500, "📖", "standard", "", 1, False, ""),
            ("Incense (5 sticks)", 10, "🕯️", "trivial", "", 1, False, ""),
            ("Vestments", 500, "👘", "standard", "", 1, False, ""),
            ("Common Clothes", 50, "👕", "trivial", "", 1, False, ""),
            ("Pouch", 50, "👝", "trivial", "", 1, False, ""),
        ],
    },
    "Artisan": {"coins_cp": 2000, "items": []},
    "Charlatan": {"coins_cp": 1500, "items": []},
    "Criminal": {"coins_cp": 1500, "items": []},
    "Entertainer": {"coins_cp": 1500, "items": []},
    "Farmer": {"coins_cp": 1000, "items": []},
    "Guard": {"coins_cp": 1000, "items": []},
    "Guide": {"coins_cp": 1000, "items": []},
    "Hermit": {"coins_cp": 500, "items": []},
    "Merchant": {"coins_cp": 1500, "items": []},
    "Noble": {"coins_cp": 2500, "items": []},
    "Sage": {"coins_cp": 1000, "items": []},
    "Sailor": {"coins_cp": 1000, "items": []},
    "Scribe": {"coins_cp": 1000, "items": []},
    "Soldier": {"coins_cp": 1000, "items": []},
    "Wayfarer": {"coins_cp": 1000, "items": []},
}

# SRD items that only the old 2014 background kits created. They stay in the
# catalogue of a new club, with the SRD price, even though no kit gives them.
CATALOGUE_ITEMS = [
    ("Disguise Kit", 2500, "🎭", "standard", "", 1, False, ""),
    ("Forgery Kit", 1500, "📝", "standard", "", 1, False, ""),
    ("Navigator's Tools", 2500, "🧭", "standard", "", 1, False, ""),
    ("Merchant's Scale", 500, "⚖️", "standard", "", 1, False, ""),
    ("Signet Ring", 500, "💍", "standard", "", 1, False, ""),
    ("Poisoner's Kit", 5000, "🧪", "standard", "", 1, False, ""),
]

# The SRD price (cp) of each item whose price was corrected.
SRD_PRICES_CP = {
    "Carpenter's Tools (Artisan's Tools)": 800,
    "Leatherworker's Tools (Artisan's Tools)": 500,
    "Mason's Tools (Artisan's Tools)": 1000,
    "Potter's Tools (Artisan's Tools)": 1000,
    "Tinker's Tools (Artisan's Tools)": 5000,
    "Weaver's Tools (Artisan's Tools)": 100,
    "Woodcarver's Tools (Artisan's Tools)": 100,
    "Lyre (Musical Instrument)": 3000,
    "Dice (Gaming Set)": 10,
    "Playing Cards (Gaming Set)": 50,
}

# The old seeded price (cp) of each item whose price was corrected to the SRD value.
# The catch-up command and the seed-name rename use it to tell an old seeded row from
# a club edit.
REPLACED_PRICES_CP = {
    "Carpenter's Tools (Artisan's Tools)": 1000,
    "Leatherworker's Tools (Artisan's Tools)": 2000,
    "Mason's Tools (Artisan's Tools)": 2000,
    "Potter's Tools (Artisan's Tools)": 2000,
    "Tinker's Tools (Artisan's Tools)": 1000,
    "Weaver's Tools (Artisan's Tools)": 2000,
    "Woodcarver's Tools (Artisan's Tools)": 2000,
    "Lyre (Musical Instrument)": 300,
    "Dice (Gaming Set)": 100,
    "Playing Cards (Gaming Set)": 100,
}

DEFAULT_TEMPLATE_NAME = "2024 D&D Default"
LEGACY_TEMPLATE_NAME = "2014 D&D Default"

# The only description the old seeder ever wrote. The catch-up command uses it to
# tell a template that was seeded the old way from one an admin has edited.
OLD_DEFAULT_TEMPLATE_DESCRIPTION = (
    "Default starting equipment per 2024 D&D Player's Handbook and Dungeon Master's Guide."
)


def _join_names(names) -> str:
    names = list(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


DEFAULT_TEMPLATE_DESCRIPTION = (
    "Starting kits from the SRD 5.2.1 (Option A). "
    f"{_join_names(BACKGROUNDS_WITHOUT_SRD_KIT)} have no SRD kit, "
    "so they give 50 GP and no items. Add a kit from your own book if you like."
)
LEGACY_TEMPLATE_DESCRIPTION = (
    "Holds the 2014 style starting kits, with weapon and armour choices and small coin "
    "amounts. Only Acolyte, the one SRD 5.1 background, has items. The other backgrounds "
    "give coins only. Set it active to give these kits to new claims."
)


class StartingEquipmentSeedError(Exception):
    """Raised when seeding starting equipment fails."""


@dataclass
class SeedSummary:
    """Summary of a seeding operation."""

    template_created: bool = False
    legacy_template_created: bool = False
    skipped: bool = False
    items_created: int = 0
    class_entries_created: int = 0
    class_entries_updated: int = 0
    background_entries_created: int = 0
    background_entries_updated: int = 0
    level_coins_created: int = 0
    level_coins_updated: int = 0
    magic_entitlements_created: int = 0
    magic_entitlements_updated: int = 0
    packs_configured: int = 0


# Seeded kit items that come from no SRD equipment table. They are not marked as SRD.
NOT_SRD_SEED_ITEM_NAMES = frozenset(
    {
        "Uniform",
        "Insignia of Rank",
        "Scroll of Pedigree",
        "Dark Common Clothes",
        "Walking Stick",
        "Wooden Shield",
        "Prayer Book",
        "Vestments",
        "Incense (5 sticks)",
    }
)


def _create_items(club: Club) -> int:
    """Create all items needed for class and background equipment.

    Returns the number of items created.
    """
    item_specs = {}

    # Collect all unique items from every kit data set. 2014 data comes first; the
    # kit tests pin equal specs for items in both sets.
    all_kits = [
        *(d["items"] for d in CLASS_EQUIPMENT.values()),
        *(d["items"] for d in BACKGROUND_EQUIPMENT.values()),
        *(d["items"] for d in CLASS_EQUIPMENT_2024.values()),
        *(d["items"] for d in BACKGROUND_EQUIPMENT_2024.values()),
        CATALOGUE_ITEMS,
    ]
    for kit_items in all_kits:
        for item_data in kit_items:
            name, value_cp, symbol, rarity, magic_type, qty, is_choice, choice_group = item_data
            if name in item_specs:
                continue
            specs = {
                "value_cp": value_cp,
                "symbol": symbol,
                "rarity": rarity,
                "magic_type": magic_type,
                "is_srd": name not in NOT_SRD_SEED_ITEM_NAMES,
            }
            # Add stacked fields for ammunition and gear
            if name in STACKED_AMMO_SPECS:
                _, _, _, _, unit_name, value_units = STACKED_AMMO_SPECS[name]
                specs["is_stacked"] = True
                specs["unit_name"] = unit_name
                specs["value_units"] = value_units
                # Weight for stacked items comes from STACKED_SEED_WEIGHTS
                if name in STACKED_SEED_WEIGHTS:
                    weight_lb, weight_units = STACKED_SEED_WEIGHTS[name]
                    specs["weight_hundredth_lb"] = round(weight_lb * 100)
                    specs["weight_units"] = weight_units
            else:
                weight_lb = STARTING_EQUIPMENT_WEIGHTS.get(name)
                if weight_lb is not None:
                    specs["weight_hundredth_lb"] = round(weight_lb * 100)
            # Add coin range fields (empty ITEM_COIN_RANGES for now)
            coin_fields = coin_range_fields(ITEM_COIN_RANGES.get(name, {}))
            specs.update(coin_fields)
            if coin_fields:
                specs["is_container"] = True
            item_specs[name] = specs

    # Add the four coin bag items from COIN_BAGS
    for bag in COIN_BAGS:
        specs = {
            "value_cp": 0,
            "symbol": "",
            "rarity": "",
            "magic_type": "",
            "is_container": True,
        }
        coin_fields = coin_range_fields(bag.coin_range)
        specs.update(coin_fields)
        item_specs[bag.name] = specs

    # Create items. One read finds the rows that exist; the missing ones go in together.
    rows_by_name: dict[str, list[Item]] = {}
    for row in Item.objects.filter(club=club, name__in=list(item_specs)):
        rows_by_name.setdefault(row.name, []).append(row)
    for name, rows in rows_by_name.items():
        if len(rows) > 1:
            raise StartingEquipmentSeedError(
                f"Multiple items named '{name}' exist for club {club}. "
                "Please resolve duplicates in the admin before seeding."
            )
    missing = [
        Item(club=club, name=name, **specs)
        for name, specs in item_specs.items()
        if name not in rows_by_name
    ]
    Item.objects.bulk_create(missing)
    created_count = len(missing)
    for name, rows in rows_by_name.items():
        item = rows[0]
        # Never overwrite weights the admin set on an existing row.
        updated = []
        if name in STACKED_AMMO_SPECS and not item.srd_edited:
            _, _, _, _, unit_name, value_units = STACKED_AMMO_SPECS[name]
            if not item.is_stacked:
                item.is_stacked = True
                updated.append("is_stacked")
            if not item.unit_name:
                item.unit_name = unit_name
                updated.append("unit_name")
            if item.value_units != value_units:
                item.value_units = value_units
                updated.append("value_units")
        if updated:
            item.save(update_fields=updated)

    return created_count


def _item_map(club: Club) -> dict[str, list[Item]]:
    """The club's items by exact name, read in one query."""
    by_name: dict[str, list[Item]] = {}
    for item in Item.objects.for_club(club):
        by_name.setdefault(item.name, []).append(item)
    return by_name


def _get_item(club: Club, name: str, items: dict[str, list[Item]] | None = None) -> Item:
    """Get item by name, raise if not found. ``items`` is a map from ``_item_map``."""
    if items is None:
        items = _item_map(club)
    rows = items.get(name, [])
    if not rows:
        raise StartingEquipmentSeedError(
            f"Item '{name}' not found for club {club}. Run without --force first to create items."
        )
    if len(rows) > 1:
        raise StartingEquipmentSeedError(
            f"Multiple items named '{name}' exist for club {club}. "
            "Please resolve duplicates in the admin before seeding."
        )
    return rows[0]


def _split_group(choice_group: str) -> tuple[str, str]:
    """Split a seed group field "group/option" into (group, option)."""
    group, _sep, option = choice_group.partition("/")
    return group, option


def kit_line_tuples(data: dict) -> list[tuple]:
    """The lines of a kit as (item name, qty, is_choice, group, option, coins_cp), in order.

    ``data["option_coins_cp"]`` maps "group/option" to coins that sit on the first line
    of that option.
    """
    option_coins = data.get("option_coins_cp", {})
    seen: set[str] = set()
    rows = []
    for name, _value, _symbol, _rarity, _magic, qty, is_choice, field in data["items"]:
        group, option = _split_group(field)
        coins = option_coins.get(field, 0) if field not in seen else 0
        seen.add(field)
        rows.append((name, qty, is_choice, group, option, coins))
    return rows


def _desired_lines(club, data: dict, items: dict[str, list[Item]]) -> list[tuple]:
    """Like ``kit_line_tuples`` with the item name replaced by the club's item id."""
    return [(_get_item(club, row[0], items).pk, *row[1:]) for row in kit_line_tuples(data)]


def _sync_lines(
    line_model,
    entry_field: str,
    entry,
    data: dict,
    items: dict[str, list[Item]] | None = None,
) -> None:
    """Make the lines of `entry` match the kit `data` exactly, in order.

    The claim grants the first option (lowest line id) of each choice group, so line
    order matters. If the existing lines have the same (item, is_choice, choice_group,
    choice_option, coins_cp) sequence in id order, only changed quantities are saved in
    place. Otherwise all lines of the entry are deleted and recreated in data order. This
    removes stale lines, such as an old fixed line that is now a choice default, or a
    renamed item.

    Callers only reach this for a new template or a forced run.
    """
    club = entry.template.club
    desired = _desired_lines(club, data, items if items is not None else _item_map(club))
    existing = list(line_model.objects.filter(**{entry_field: entry}).order_by("id"))

    def shape(row):
        return (row[0], *row[2:])

    existing_shape = [
        (ln.item_id, ln.is_choice, ln.choice_group, ln.choice_option, ln.coins_cp)
        for ln in existing
    ]
    if existing_shape == [shape(d) for d in desired]:
        for line, d in zip(existing, desired, strict=True):
            if line.quantity != d[1]:
                line.quantity = d[1]
                line.save(update_fields=["quantity"])
        return

    line_model.objects.filter(**{entry_field: entry}).delete()
    line_model.objects.bulk_create(
        line_model(
            **{entry_field: entry},
            item_id=item_id,
            quantity=qty,
            is_choice=is_choice,
            choice_group=group,
            choice_option=option,
            coins_cp=coins,
        )
        for item_id, qty, is_choice, group, option, coins in desired
    )


def _gold_option(data: dict) -> int | None:
    """The gold-only amount for a kit; None when there is no kit to give up."""
    return data.get("option_b_cp") if data["items"] else None


def _create_class_entries(
    template: StartingEquipmentTemplate,
    class_equipment: dict,
    force: bool,
    items: dict[str, list[Item]],
) -> tuple[int, int]:
    """Create StartingEquipmentClassEntry for each class.

    Returns (created_count, updated_count).
    """
    club = template.club
    created_count = 0
    updated_count = 0

    for class_name, class_data in class_equipment.items():
        class_option = CharacterClass.objects.for_club(club).get(name=class_name)
        entry, created = StartingEquipmentClassEntry.objects.get_or_create(
            template=template,
            class_option=class_option,
            defaults={
                "min_level": 1,
                "max_level": 20,
                "coins_cp": class_data["coins_cp"],
                "gold_option_cp": _gold_option(class_data),
            },
        )
        if created:
            created_count += 1
        elif force:
            entry.coins_cp = class_data["coins_cp"]
            entry.gold_option_cp = _gold_option(class_data)
            entry.save(update_fields=["coins_cp", "gold_option_cp"])
            updated_count += 1

        if created or force:
            _sync_lines(StartingEquipmentClassLine, "class_entry", entry, class_data, items)

    return created_count, updated_count


def _create_background_entries(
    template: StartingEquipmentTemplate,
    background_equipment: dict,
    force: bool,
    items: dict[str, list[Item]],
) -> tuple[int, int]:
    """Create StartingEquipmentBackgroundEntry for each background.

    Returns (created_count, updated_count).
    """
    club = template.club
    created_count = 0
    updated_count = 0

    for bg_name, bg_data in background_equipment.items():
        bg_option = Background.objects.for_club(club).get(name=bg_name)
        entry, created = StartingEquipmentBackgroundEntry.objects.get_or_create(
            template=template,
            background_option=bg_option,
            defaults={
                "coins_cp": bg_data["coins_cp"],
                "gold_option_cp": _gold_option(bg_data),
            },
        )
        if created:
            created_count += 1
        elif force:
            entry.coins_cp = bg_data["coins_cp"]
            entry.gold_option_cp = _gold_option(bg_data)
            entry.save(update_fields=["coins_cp", "gold_option_cp"])
            updated_count += 1

        if created or force:
            _sync_lines(StartingEquipmentBackgroundLine, "background_entry", entry, bg_data, items)

    return created_count, updated_count


def _create_level_coins(
    template: StartingEquipmentTemplate,
    force: bool,
    items: dict[str, list[Item]],
    fresh: bool = False,
) -> tuple[int, int]:
    """Create StartingEquipmentLevelCoins for levels 2-20.

    ``fresh`` means the template is new and empty: insert all rows at once.

    Returns (created_count, updated_count).
    """
    created_count = 0
    updated_count = 0

    if fresh:
        StartingEquipmentLevelCoins.objects.bulk_create(
            StartingEquipmentLevelCoins(
                template=template,
                level=level,
                coins_cp=0,
                coin_bag=_get_item(template.club, bag_for_level(level).name, items),
            )
            for level in range(2, 21)
        )
        return 19, 0

    for level in range(2, 21):
        bag = bag_for_level(level)
        bag_item = _get_item(template.club, bag.name, items)
        lc, created = StartingEquipmentLevelCoins.objects.get_or_create(
            template=template,
            level=level,
            defaults={"coins_cp": 0, "coin_bag": bag_item},
        )
        if created:
            created_count += 1
        elif force:
            lc.coins_cp = 0
            lc.coin_bag = bag_item
            lc.save(update_fields=["coins_cp", "coin_bag"])
            updated_count += 1

    return created_count, updated_count


def _create_magic_entitlements(
    template: StartingEquipmentTemplate, force: bool, fresh: bool = False
) -> tuple[int, int]:
    """Create MagicEntitlement rows from DMG_MAGIC_TABLE.

    ``fresh`` means the template is new and empty: insert all rows at once.

    Returns (created_count, updated_count).
    """
    created_count = 0
    updated_count = 0

    if fresh:
        MagicEntitlement.objects.bulk_create(
            MagicEntitlement(
                template=template,
                min_level=min_level,
                max_level=max_level,
                rarity=rarity.value,
                count=count,
            )
            for min_level, max_level, rarity, count in DMG_MAGIC_TABLE
        )
        return len(DMG_MAGIC_TABLE), 0

    for min_level, max_level, rarity, count in DMG_MAGIC_TABLE:
        ent, created = MagicEntitlement.objects.get_or_create(
            template=template,
            min_level=min_level,
            max_level=max_level,
            rarity=rarity.value,
            defaults={"count": count},
        )
        if created:
            created_count += 1
        elif force:
            ent.count = count
            ent.save(update_fields=["count"])
            updated_count += 1

    return created_count, updated_count


def ensure_seed_items(club: Club) -> tuple[int, int]:
    """Create the seed items and configure the packs. Idempotent.

    Returns (items_created, packs_configured).
    """
    items_created = _create_items(club)
    try:
        packs = seed_pack_containers(club).configured
    except PackSeedingError as err:
        raise StartingEquipmentSeedError(str(err)) from err
    return items_created, packs


def seed_template_contents(
    template: StartingEquipmentTemplate,
    *,
    class_data: dict,
    background_data: dict,
    force: bool = False,
    summary: SeedSummary | None = None,
    fresh: bool = False,
) -> SeedSummary:
    """Fill a template with class and background kits, level coins and magic entitlements.

    Items must exist already (see `ensure_seed_items`). Entries and rows that exist
    are left alone unless `force` is True.
    `fresh` says the template was just created, so its level coins and magic
    entitlements are inserted in bulk.
    """
    summary = summary or SeedSummary()
    items = _item_map(template.club)
    (
        summary.class_entries_created,
        summary.class_entries_updated,
    ) = _create_class_entries(template, class_data, force, items)
    (
        summary.background_entries_created,
        summary.background_entries_updated,
    ) = _create_background_entries(template, background_data, force, items)
    (
        summary.level_coins_created,
        summary.level_coins_updated,
    ) = _create_level_coins(template, force, items, fresh)
    (
        summary.magic_entitlements_created,
        summary.magic_entitlements_updated,
    ) = _create_magic_entitlements(template, force, fresh)
    return summary


def _data_for(name: str) -> tuple[dict, dict, str]:
    if name == LEGACY_TEMPLATE_NAME:
        return CLASS_EQUIPMENT, BACKGROUND_EQUIPMENT, LEGACY_TEMPLATE_DESCRIPTION
    return CLASS_EQUIPMENT_2024, BACKGROUND_EQUIPMENT_2024, DEFAULT_TEMPLATE_DESCRIPTION


def _seed_one_template(club: Club, name: str, force: bool) -> tuple[SeedSummary, bool]:
    """Seed one template by name. Returns (summary, skipped)."""
    class_data, background_data, description = _data_for(name)
    has_active = StartingEquipmentTemplate.objects.filter(club=club, is_active=True).exists()
    template, created = StartingEquipmentTemplate.objects.get_or_create(
        club=club,
        name=name,
        defaults={"description": description, "is_active": not has_active},
    )
    summary = SeedSummary(template_created=created)
    if not created and not force:
        summary.skipped = True
        return summary, True
    seed_template_contents(
        template,
        class_data=class_data,
        background_data=background_data,
        force=force,
        summary=summary,
        fresh=created and not force,
    )
    return summary, False


def seed_default_starting_equipment(
    club: Club,
    *,
    name: str | None = None,
    force: bool = False,
) -> SeedSummary:
    """Seed the default starting equipment templates for a club.

    With `name=None` this seeds "2024 D&D Default" (SRD 5.2.1 kits). When that
    template is created in this run, "2014 D&D Default" (the 2014 style kits) is
    created too, inactive. A club that already has the 2024 template never gets a
    new template from this path; `seed_rules_edition_templates` does that.

    With `name` given, only that template is seeded. "2014 D&D Default" gets the
    2014 data, any other name gets the 2024 data.

    A new template is active only when the club has no active template.

    This function is idempotent: if the template already exists and `force`
    is False, it returns a summary with `skipped=True` and makes no changes
    to the template/lines. However, pack seeding runs on every run (it is
    idempotent and safe). If `force` is True, existing entries are updated
    to match the default data: coins are overwritten, and each entry's lines
    are made to match the data exactly (stale lines are removed). A forced run
    on a template that already matches writes no lines.

    Raises:
        StartingEquipmentSeedError: If duplicate items exist or items are missing.
    """
    with transaction.atomic():
        # First, seed default character options (classes, backgrounds) for this club
        seed_default_options(club)

        # Items and pack containers are seeded on every run, even when the
        # template is skipped. Both steps are idempotent.
        items_created, packs = ensure_seed_items(club)

        primary = name or DEFAULT_TEMPLATE_NAME
        summary, skipped = _seed_one_template(club, primary, force)
        summary.items_created = items_created
        summary.packs_configured = packs

        if name is None and (summary.template_created or force):
            exists = StartingEquipmentTemplate.objects.filter(
                club=club, name=LEGACY_TEMPLATE_NAME
            ).exists()
            if summary.template_created or exists:
                legacy, _ = _seed_one_template(club, LEGACY_TEMPLATE_NAME, force)
                summary.legacy_template_created = legacy.template_created
        return summary

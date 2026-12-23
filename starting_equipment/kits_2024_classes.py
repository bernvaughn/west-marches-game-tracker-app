"""2024 class starting kits from SRD 5.2.1 (CC-BY-4.0), Option A.

Source: the "Starting Equipment" line of each class's Core Traits table in the
SRD 5.2.1 PDF. Each class has an Option A kit plus gold, and an Option B that is
gold only. Fighter is the exception: A and B are two kits and C is gold only.

Shape and modelling rules match ``CLASS_EQUIPMENT`` in ``starting_equipment/seeding.py``
(see the comment above it). Each item tuple is
``(name, value_cp, symbol, rarity, magic_type, quantity, is_choice, choice_group)``.

- ``coins_cp`` is the Option A gold.
- ``option_b_cp`` is the gold you take instead of the kit. For Fighter it is option C
  (155 GP), because A and B are two kits.
- The group field may read ``"group/option"``. Lines with the same group and option form
  one option. ``"option_coins_cp"`` maps such a key to coins on the first line of the option.
  Fighter uses it for the 4 GP of kit A and the 11 GP of kit B.
- Bard ("Musical Instrument of your choice") and Monk ("Artisan's Tools or Musical
  Instrument") each have one choice group. The first line is the default.
- Focus items that are weapons (Druidic Focus (Quarterstaff), Arcane Focus
  (Quarterstaff)) are the Quarterstaff item. "Holy Symbol" is "Amulet (Holy Symbol)".
- "Book (occult lore)" (Warlock) is the existing "Book" item.
- Arrows are a stacked item: quantity counts arrows, not bundles.

This module must not import ``seeding``: ``seeding`` will import it.
"""

# Names that are new to the catalogue, with their SRD price in copper.
# The Ranger sprig is not here: it already exists in shops/gear.py.
NEW_ITEM_PRICES_CP = {
    "Chain Shirt": 5000,
    "Flail": 1000,
    "Studded Leather Armor": 4500,
}

# The 5 SRD instruments and 7 SRD artisan's tools that were added to the catalogue on
# 2026-12-22 (name, price in cp, symbol). Kit choice groups append them after the old lines.
_NEW_INSTRUMENTS = [
    ("Bagpipes (Musical Instrument)", 3000, "🎵"),
    ("Dulcimer (Musical Instrument)", 2500, "🎵"),
    ("Pan Flute (Musical Instrument)", 1200, "🎵"),
    ("Shawm (Musical Instrument)", 200, "🎵"),
    ("Viol (Musical Instrument)", 3000, "🎵"),
]
_NEW_TOOLS = [
    ("Alchemist's Supplies (Artisan's Tools)", 5000, "🧪"),
    ("Cartographer's Tools (Artisan's Tools)", 1500, "🔨"),
    ("Cobbler's Tools (Artisan's Tools)", 500, "🔨"),
    ("Cook's Utensils (Artisan's Tools)", 100, "🔨"),
    ("Glassblower's Tools (Artisan's Tools)", 3000, "🔨"),
    ("Jeweler's Tools (Artisan's Tools)", 2500, "🔨"),
    ("Painter's Supplies (Artisan's Tools)", 1000, "🔨"),
]

NEW_ITEM_PRICES_CP.update({n: cp for n, cp, _ in _NEW_TOOLS})


def _choice_lines(specs, group):
    return [(name, cp, sym, "standard", "", 1, True, group) for name, cp, sym in specs]


NEW_INSTRUMENT_LINES = _choice_lines(_NEW_INSTRUMENTS, "instrument")

_BARD_INSTRUMENTS = [
    ("Lute (Musical Instrument)", 3500, "🎵", "standard", "", 1, True, "instrument"),
    ("Flute (Musical Instrument)", 200, "🎵", "standard", "", 1, True, "instrument"),
    ("Lyre (Musical Instrument)", 3000, "🎵", "standard", "", 1, True, "instrument"),
    ("Horn (Musical Instrument)", 300, "📯", "standard", "", 1, True, "instrument"),
    ("Drum (Musical Instrument)", 600, "🥁", "standard", "", 1, True, "instrument"),
    *NEW_INSTRUMENT_LINES,
]

_MONK_TOOLS_OR_INSTRUMENT = [
    (
        "Woodcarver's Tools (Artisan's Tools)",
        100,
        "🔨",
        "standard",
        "",
        1,
        True,
        "tools_or_instrument",
    ),
    (
        "Brewer's Supplies (Artisan's Tools)",
        2000,
        "🍺",
        "standard",
        "",
        1,
        True,
        "tools_or_instrument",
    ),
    (
        "Calligrapher's Supplies (Artisan's Tools)",
        1000,
        "🖋️",
        "standard",
        "",
        1,
        True,
        "tools_or_instrument",
    ),
    (
        "Carpenter's Tools (Artisan's Tools)",
        800,
        "🔨",
        "standard",
        "",
        1,
        True,
        "tools_or_instrument",
    ),
    (
        "Leatherworker's Tools (Artisan's Tools)",
        500,
        "🔨",
        "standard",
        "",
        1,
        True,
        "tools_or_instrument",
    ),
    ("Mason's Tools (Artisan's Tools)", 1000, "🔨", "standard", "", 1, True, "tools_or_instrument"),
    (
        "Potter's Tools (Artisan's Tools)",
        1000,
        "🏺",
        "standard",
        "",
        1,
        True,
        "tools_or_instrument",
    ),
    ("Smith's Tools (Artisan's Tools)", 2000, "🔨", "standard", "", 1, True, "tools_or_instrument"),
    (
        "Tinker's Tools (Artisan's Tools)",
        5000,
        "🔧",
        "standard",
        "",
        1,
        True,
        "tools_or_instrument",
    ),
    (
        "Weaver's Tools (Artisan's Tools)",
        100,
        "🧵",
        "standard",
        "",
        1,
        True,
        "tools_or_instrument",
    ),
    ("Lute (Musical Instrument)", 3500, "🎵", "standard", "", 1, True, "tools_or_instrument"),
    ("Flute (Musical Instrument)", 200, "🎵", "standard", "", 1, True, "tools_or_instrument"),
    ("Lyre (Musical Instrument)", 3000, "🎵", "standard", "", 1, True, "tools_or_instrument"),
    ("Horn (Musical Instrument)", 300, "📯", "standard", "", 1, True, "tools_or_instrument"),
    ("Drum (Musical Instrument)", 600, "🥁", "standard", "", 1, True, "tools_or_instrument"),
    *_choice_lines(_NEW_TOOLS + _NEW_INSTRUMENTS, "tools_or_instrument"),
]

CLASS_EQUIPMENT_2024 = {
    "Barbarian": {
        "coins_cp": 1500,
        "option_b_cp": 7500,
        "items": [
            ("Greataxe", 3000, "🪓", "standard", "", 1, False, ""),
            ("Handaxe", 500, "🪓", "standard", "", 4, False, ""),
            ("Explorer's Pack", 1000, "🎒", "standard", "", 1, False, ""),
        ],
    },
    "Bard": {
        "coins_cp": 1900,
        "option_b_cp": 9000,
        "items": [
            ("Leather Armor", 1000, "🧥", "standard", "", 1, False, ""),
            ("Dagger", 200, "🗡️", "standard", "", 2, False, ""),
            ("Entertainer's Pack", 4000, "🎒", "standard", "", 1, False, ""),
            *_BARD_INSTRUMENTS,
        ],
    },
    "Cleric": {
        "coins_cp": 700,
        "option_b_cp": 11000,
        "items": [
            ("Chain Shirt", 5000, "🛡️", "standard", "", 1, False, ""),
            ("Shield", 1000, "🛡️", "standard", "", 1, False, ""),
            ("Mace", 500, "⚔️", "standard", "", 1, False, ""),
            ("Amulet (Holy Symbol)", 500, "✝️", "standard", "", 1, False, ""),
            ("Priest's Pack", 3300, "🎒", "standard", "", 1, False, ""),
        ],
    },
    "Druid": {
        "coins_cp": 900,
        "option_b_cp": 5000,
        "items": [
            ("Leather Armor", 1000, "🧥", "standard", "", 1, False, ""),
            ("Shield", 1000, "🛡️", "standard", "", 1, False, ""),
            ("Sickle", 100, "🔪", "standard", "", 1, False, ""),
            ("Quarterstaff", 20, "🪄", "standard", "", 1, False, ""),
            ("Explorer's Pack", 1000, "🎒", "standard", "", 1, False, ""),
            ("Herbalism Kit", 500, "🌿", "standard", "", 1, False, ""),
        ],
    },
    "Fighter": {
        # Kit A and kit B are options of the "kit" group, each with its own gold on the
        # first line of the option. The entry itself holds no coins.
        "coins_cp": 0,
        "option_b_cp": 15500,
        "option_coins_cp": {"kit/a": 400, "kit/b": 1100},
        "items": [
            ("Chain Mail", 7500, "🛡️", "standard", "", 1, True, "kit/a"),
            ("Greatsword", 5000, "🗡️", "fine", "", 1, True, "kit/a"),
            ("Flail", 1000, "⚔️", "standard", "", 1, True, "kit/a"),
            ("Javelin", 50, "🏹", "standard", "", 8, True, "kit/a"),
            ("Dungeoneer's Pack", 1200, "🎒", "standard", "", 1, True, "kit/a"),
            ("Studded Leather Armor", 4500, "🧥", "standard", "", 1, True, "kit/b"),
            ("Scimitar", 2500, "🗡️", "fine", "", 1, True, "kit/b"),
            ("Shortsword", 1000, "🗡️", "fine", "", 1, True, "kit/b"),
            ("Longbow", 5000, "🏹", "fine", "", 1, True, "kit/b"),
            ("Arrows", 100, "🏹", "trivial", "", 20, True, "kit/b"),
            ("Quiver", 100, "🏹", "trivial", "", 1, True, "kit/b"),
            ("Dungeoneer's Pack", 1200, "🎒", "standard", "", 1, True, "kit/b"),
        ],
    },
    "Monk": {
        "coins_cp": 1100,
        "option_b_cp": 5000,
        "items": [
            ("Spear", 100, "🏹", "standard", "", 1, False, ""),
            ("Dagger", 200, "🗡️", "standard", "", 5, False, ""),
            ("Explorer's Pack", 1000, "🎒", "standard", "", 1, False, ""),
            *_MONK_TOOLS_OR_INSTRUMENT,
        ],
    },
    "Paladin": {
        "coins_cp": 900,
        "option_b_cp": 15000,
        "items": [
            ("Chain Mail", 7500, "🛡️", "standard", "", 1, False, ""),
            ("Shield", 1000, "🛡️", "standard", "", 1, False, ""),
            ("Longsword", 1500, "🗡️", "fine", "", 1, False, ""),
            ("Javelin", 50, "🏹", "standard", "", 6, False, ""),
            ("Amulet (Holy Symbol)", 500, "✝️", "standard", "", 1, False, ""),
            ("Priest's Pack", 3300, "🎒", "standard", "", 1, False, ""),
        ],
    },
    "Ranger": {
        "coins_cp": 700,
        "option_b_cp": 15000,
        "items": [
            ("Studded Leather Armor", 4500, "🧥", "standard", "", 1, False, ""),
            ("Scimitar", 2500, "🗡️", "fine", "", 1, False, ""),
            ("Shortsword", 1000, "🗡️", "fine", "", 1, False, ""),
            ("Longbow", 5000, "🏹", "fine", "", 1, False, ""),
            ("Arrows", 100, "🏹", "trivial", "", 20, False, ""),
            ("Quiver", 100, "🏹", "trivial", "", 1, False, ""),
            ("Sprig of Mistletoe (Druidic Focus)", 100, "🌿", "trivial", "", 1, False, ""),
            ("Explorer's Pack", 1000, "🎒", "standard", "", 1, False, ""),
        ],
    },
    "Rogue": {
        "coins_cp": 800,
        "option_b_cp": 10000,
        "items": [
            ("Leather Armor", 1000, "🧥", "standard", "", 1, False, ""),
            ("Dagger", 200, "🗡️", "standard", "", 2, False, ""),
            ("Shortsword", 1000, "🗡️", "fine", "", 1, False, ""),
            ("Shortbow", 2500, "🏹", "fine", "", 1, False, ""),
            ("Arrows", 100, "🏹", "trivial", "", 20, False, ""),
            ("Quiver", 100, "🏹", "trivial", "", 1, False, ""),
            ("Thieves' Tools", 2500, "🔧", "standard", "", 1, False, ""),
            ("Burglar's Pack", 1600, "🎒", "standard", "", 1, False, ""),
        ],
    },
    "Sorcerer": {
        "coins_cp": 2800,
        "option_b_cp": 5000,
        "items": [
            ("Spear", 100, "🏹", "standard", "", 1, False, ""),
            ("Dagger", 200, "🗡️", "standard", "", 2, False, ""),
            ("Crystal (Arcane Focus)", 1000, "💎", "standard", "", 1, False, ""),
            ("Dungeoneer's Pack", 1200, "🎒", "standard", "", 1, False, ""),
        ],
    },
    "Warlock": {
        "coins_cp": 1500,
        "option_b_cp": 10000,
        "items": [
            ("Leather Armor", 1000, "🧥", "standard", "", 1, False, ""),
            ("Sickle", 100, "🔪", "standard", "", 1, False, ""),
            ("Dagger", 200, "🗡️", "standard", "", 2, False, ""),
            ("Orb (Arcane Focus)", 2000, "🔮", "standard", "", 1, False, ""),
            ("Book", 2500, "📖", "standard", "", 1, False, ""),
            ("Scholar's Pack", 4000, "🎒", "standard", "", 1, False, ""),
        ],
    },
    "Wizard": {
        "coins_cp": 500,
        "option_b_cp": 5500,
        "items": [
            ("Dagger", 200, "🗡️", "standard", "", 2, False, ""),
            ("Quarterstaff", 20, "🪄", "standard", "", 1, False, ""),
            ("Robe", 100, "👘", "trivial", "", 1, False, ""),
            ("Spellbook", 5000, "📖", "standard", "", 1, False, ""),
            ("Scholar's Pack", 4000, "🎒", "standard", "", 1, False, ""),
        ],
    },
}

"""2024 starting kits for the 16 default backgrounds.

Source: SRD 5.2.1, page 83 (CC-BY-4.0). The SRD has four backgrounds: Acolyte,
Criminal, Sage and Soldier. Each gets its Option A kit and gold here. The other
12 default backgrounds get 50 GP and no items, because their kits are not in the
SRD.

The data has the same shape as ``BACKGROUND_EQUIPMENT`` in ``seeding.py``. Each
item tuple is ``(name, value_cp, symbol, rarity, magic_type, quantity, is_choice,
choice_group)``. The choice-group rules are in the comment above ``CLASS_EQUIPMENT``
in ``seeding.py``. ``option_b_cp`` is the gold a player takes instead of the kit.

This module imports nothing from ``seeding.py``, so ``seeding.py`` can import it.
"""

OPTION_B_CP = 5000  # 50 GP

SRD_KIT_BACKGROUNDS = ("Acolyte", "Criminal", "Sage", "Soldier")

# Default backgrounds without an SRD 5.2.1 kit, in DEFAULT_BACKGROUNDS order.
BACKGROUNDS_WITHOUT_SRD_KIT = (
    "Artisan",
    "Charlatan",
    "Entertainer",
    "Farmer",
    "Guard",
    "Guide",
    "Hermit",
    "Merchant",
    "Noble",
    "Sailor",
    "Scribe",
    "Wayfarer",
)

_SRD_KITS = {
    "Acolyte": {
        "coins_cp": 800,  # 8 gp
        "option_b_cp": OPTION_B_CP,
        "items": [
            (
                "Calligrapher's Supplies (Artisan's Tools)",
                1000,
                "🖋️",
                "standard",
                "",
                1,
                False,
                "",
            ),
            ("Prayers (Book)", 2500, "📖", "standard", "", 1, False, ""),
            ("Amulet (Holy Symbol)", 500, "✝️", "standard", "", 1, False, ""),
            ("Parchment (one sheet)", 10, "📜", "trivial", "", 10, False, ""),
            ("Robe", 100, "👘", "standard", "", 1, False, ""),
        ],
    },
    "Criminal": {
        "coins_cp": 1600,  # 16 gp
        "option_b_cp": OPTION_B_CP,
        "items": [
            ("Dagger", 200, "🗡️", "standard", "", 2, False, ""),
            ("Thieves' Tools", 2500, "🔧", "standard", "", 1, False, ""),
            ("Crowbar", 200, "🔨", "standard", "", 1, False, ""),
            ("Pouch", 50, "👝", "trivial", "", 2, False, ""),
            ("Traveler's Clothes", 200, "👕", "standard", "", 1, False, ""),
        ],
    },
    "Sage": {
        "coins_cp": 800,  # 8 gp
        "option_b_cp": OPTION_B_CP,
        "items": [
            ("Quarterstaff", 200, "🪄", "standard", "", 1, False, ""),
            (
                "Calligrapher's Supplies (Artisan's Tools)",
                1000,
                "🖋️",
                "standard",
                "",
                1,
                False,
                "",
            ),
            ("History (Book)", 2500, "📖", "standard", "", 1, False, ""),
            ("Parchment (one sheet)", 10, "📜", "trivial", "", 8, False, ""),
            ("Robe", 100, "👘", "standard", "", 1, False, ""),
        ],
    },
    "Soldier": {
        "coins_cp": 1400,  # 14 gp
        "option_b_cp": OPTION_B_CP,
        "items": [
            ("Spear", 100, "🏹", "standard", "", 1, False, ""),
            ("Shortbow", 2500, "🏹", "fine", "", 1, False, ""),
            ("Arrows", 100, "🏹", "trivial", "", 20, False, ""),
            # gaming_set: one gaming set (same as above); Dice is the default
            ("Dice (Gaming Set)", 100, "🎲", "trivial", "", 1, True, "gaming_set"),
            ("Playing Cards (Gaming Set)", 100, "🎴", "trivial", "", 1, True, "gaming_set"),
            ("Dragonchess (Gaming Set)", 100, "♟️", "trivial", "", 1, True, "gaming_set"),
            ("Three-Dragon Ante (Gaming Set)", 100, "🃏", "trivial", "", 1, True, "gaming_set"),
            ("Healer's Kit", 500, "🩹", "standard", "", 1, False, ""),
            ("Quiver", 100, "🏹", "trivial", "", 1, False, ""),
            ("Traveler's Clothes", 200, "👕", "standard", "", 1, False, ""),
        ],
    },
}

BACKGROUND_EQUIPMENT_2024 = {
    **_SRD_KITS,
    **{
        name: {"coins_cp": OPTION_B_CP, "option_b_cp": OPTION_B_CP, "items": []}
        for name in BACKGROUNDS_WITHOUT_SRD_KIT
    },
}

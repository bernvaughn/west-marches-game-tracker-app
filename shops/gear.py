"""General Store gear list from the 2024 SRD 5.2 Adventuring Gear and Ammunition tables.

Source: the official SRD 5.2.1 PDF, Equipment chapter (pages 91-100). Weights for items
that come from the 2014 kits (Common Clothes, Merchant's Scale) use the SRD 5.1 PDF
(page 69).
Ammunition is sold by the book's bundle (e.g., Arrows (20), not per arrow).
Magic rows (Potion of Healing, Spell Scrolls) are excluded.

Stacked items: items whose name in the book includes a count (e.g., "Arrows (20)")
are seeded as a single stacked item with a plain name ("Arrows"), a unit name
("arrow"), and value_units equal to the bundle size. The General Store sells them
as a bundle line of that size at the same total price. Starting equipment grants
the same stacked item in units (e.g., 20 arrows), not a separate plain item.

Item names use the clearer "Variant (Kind)" form from items.seed_names
(VARIANT_RENAMES) so the store catalogue matches the starting-equipment seeds.
"""

from dataclasses import dataclass

from items.seed_names import MAP_CASE, SCROLL_CASE
from items.seed_weights import STACKED_SEED_WEIGHTS


@dataclass(frozen=True)
class GearItem:
    """A single gear entry.

    Attributes:
        name: Item name as shown in the catalogue (plain name for stacked items).
        value_cp: Total value in copper for `value_units` units (or for the whole
            item if not stacked).
        icon: Emoji symbol.
        description: Short description shown in the catalogue. Defaults to "".
        unit_name: Singular unit name for stacked items (e.g., "arrow"). If
            provided, the item is seeded as stacked with this unit name.
        value_units: How many units the `value_cp` covers for stacked items.
            Default 1 (plain item).
        weight_lb: Weight of `weight_units` units in pounds (SRD 5.2.1). None where
            the SRD lists no weight. For stacked items this is the weight of the
            whole bundle (e.g. 1 lb for 20 arrows).
        weight_units: How many units the `weight_lb` covers for stacked items.
            Default 1 (plain item).
    """

    name: str
    value_cp: int
    icon: str
    description: str = ""
    unit_name: str | None = None
    value_units: int = 1
    weight_lb: float | None = None
    weight_units: int = 1
    coins_min_cp: int | None = None
    coins_max_cp: int | None = None
    coins_round_cp: int | None = None
    """Optional coin range for a container item (in copper). If set, the item is
    seeded as a container with this coin range. No gear gets a range today.
    """


def _stacked_weight(name: str) -> tuple[float | None, int]:
    """Return (weight_lb, weight_units) for a stacked item from the seed table."""
    if name in STACKED_SEED_WEIGHTS:
        return STACKED_SEED_WEIGHTS[name]
    return None, 1


GENERAL_STORE_GEAR = [
    GearItem("Acid", 2500, "🧪", weight_lb=1),
    GearItem("Alchemist's Fire", 5000, "🔥", weight_lb=1),
    GearItem("Antitoxin", 5000, "🧪"),
    GearItem("Crystal (Arcane Focus)", 1000, "🔮", weight_lb=1),
    GearItem("Orb (Arcane Focus)", 2000, "🔮", weight_lb=3),
    GearItem("Rod (Arcane Focus)", 1000, "🪄", weight_lb=2),
    GearItem("Staff (Arcane Focus)", 500, "🪄", weight_lb=4),
    GearItem("Wand (Arcane Focus)", 1000, "🪄", weight_lb=1),
    GearItem(
        "Arrows",
        100,
        "🏹",
        unit_name="arrow",
        value_units=20,
        weight_lb=_stacked_weight("Arrows")[0],
        weight_units=_stacked_weight("Arrows")[1],
    ),
    GearItem(
        "Crossbow Bolts",
        100,
        "🏹",
        unit_name="bolt",
        value_units=20,
        weight_lb=_stacked_weight("Crossbow Bolts")[0],
        weight_units=_stacked_weight("Crossbow Bolts")[1],
    ),
    GearItem(
        "Firearm Bullets",
        300,
        "⚪",
        unit_name="bullet",
        value_units=10,
        weight_lb=_stacked_weight("Firearm Bullets")[0],
        weight_units=_stacked_weight("Firearm Bullets")[1],
    ),
    GearItem(
        "Sling Bullets",
        4,
        "⚪",
        unit_name="bullet",
        value_units=20,
        weight_lb=_stacked_weight("Sling Bullets")[0],
        weight_units=_stacked_weight("Sling Bullets")[1],
    ),
    GearItem(
        "Needles",
        100,
        "📌",
        unit_name="needle",
        value_units=50,
        weight_lb=_stacked_weight("Needles")[0],
        weight_units=_stacked_weight("Needles")[1],
    ),
    GearItem("Backpack", 200, "🎒", weight_lb=5),
    GearItem(
        "Ball Bearings",
        100,
        "⚪",
        unit_name="ball bearing",
        value_units=1000,
        weight_lb=_stacked_weight("Ball Bearings")[0],
        weight_units=_stacked_weight("Ball Bearings")[1],
    ),
    GearItem("Barrel", 200, "🛢️", weight_lb=70),
    GearItem("Basket", 40, "🧺", weight_lb=2),
    GearItem("Bedroll", 100, "🛌", weight_lb=7),
    GearItem("Bell", 100, "🔔"),
    GearItem("Blanket", 50, "🛌", weight_lb=3),
    GearItem("Block and Tackle", 100, "⚙️", weight_lb=5),
    GearItem("Book", 2500, "📖", weight_lb=5),
    GearItem("Bottle, Glass", 200, "🍾", weight_lb=2),
    GearItem("Bucket", 5, "🪣", weight_lb=2),
    GearItem("Burglar's Pack", 1600, "🎒"),
    GearItem(
        "Caltrops",
        100,
        "📌",
        unit_name="caltrop",
        value_units=20,
        weight_lb=_stacked_weight("Caltrops")[0],
        weight_units=_stacked_weight("Caltrops")[1],
    ),
    GearItem("Candle", 1, "🕯️"),
    GearItem("Case, Crossbow Bolt", 100, "🧰", weight_lb=1),
    GearItem(MAP_CASE, 100, "🗺️", description="Holds rolled maps."),
    GearItem(SCROLL_CASE, 100, "📜", description="Holds scrolls."),
    GearItem("Chain", 500, "⛓️", weight_lb=10),
    GearItem("Chest", 500, "🧰", weight_lb=25),
    GearItem("Climber's Kit", 2500, "🧗", weight_lb=12),
    GearItem("Fine Clothes", 1500, "👔", weight_lb=6),
    GearItem("Traveler's Clothes", 200, "👕", weight_lb=4),
    GearItem("Component Pouch", 2500, "💼", weight_lb=2),
    GearItem("Costume", 500, "🎭", weight_lb=4),
    GearItem("Crowbar", 200, "🔨", weight_lb=5),
    GearItem("Diplomat's Pack", 3900, "🎒"),
    GearItem("Sprig of Mistletoe (Druidic Focus)", 100, "🌿"),
    GearItem("Staff (Druidic Focus)", 500, "🪄", weight_lb=4),
    GearItem("Yew Wand (Druidic Focus)", 1000, "🪄", weight_lb=1),
    GearItem("Dungeoneer's Pack", 1200, "🎒"),
    GearItem("Entertainer's Pack", 4000, "🎒"),
    GearItem("Explorer's Pack", 1000, "🎒"),
    GearItem("Flask", 2, "🍶", weight_lb=1),
    GearItem("Grappling Hook", 200, "🪝", weight_lb=4),
    GearItem("Healer's Kit", 500, "🩹", weight_lb=3),
    GearItem("Amulet (Holy Symbol)", 500, "✝️", weight_lb=1),
    GearItem("Emblem (Holy Symbol)", 500, "✝️"),
    GearItem("Reliquary (Holy Symbol)", 500, "✝️", weight_lb=2),
    GearItem("Holy Water", 2500, "💧", weight_lb=1),
    GearItem("Hunting Trap", 500, "🪤", weight_lb=25),
    GearItem("Ink (1 oz)", 1000, "🖋️"),
    GearItem("Ink Pen", 2, "🖋️"),
    GearItem("Jug", 2, "🏺", weight_lb=4),
    GearItem("Ladder", 10, "🪜", weight_lb=25),
    GearItem("Lamp", 50, "🪔", weight_lb=1),
    GearItem("Lantern, Bullseye", 1000, "🔦", weight_lb=2),
    GearItem("Lantern, Hooded", 500, "🏮", weight_lb=2),
    GearItem("Lock", 1000, "🔒", weight_lb=1),
    GearItem("Magnifying Glass", 10000, "🔍"),
    GearItem("Manacles", 200, "⛓️", weight_lb=6),
    GearItem("Map", 100, "🗺️"),
    GearItem("Mirror", 500, "🪞"),
    GearItem("Net", 100, "🕸️", weight_lb=3),
    GearItem("Oil (flask)", 10, "🛢️", weight_lb=1),
    GearItem("Paper (one sheet)", 20, "📄"),
    GearItem("Parchment (one sheet)", 10, "📜"),
    GearItem("Perfume (vial)", 500, "🧴"),
    GearItem("Poison, Basic", 10000, "☠️"),
    GearItem("Pole", 5, "📏", weight_lb=7),
    GearItem("Pot, Iron", 200, "🍲", weight_lb=10),
    GearItem("Pouch", 50, "👝", weight_lb=1),
    GearItem("Priest's Pack", 3300, "🎒"),
    GearItem("Quiver", 100, "🏹", weight_lb=1),
    GearItem("Ram, Portable", 400, "🐏", weight_lb=35),
    GearItem("Ration", 50, "🍞"),
    GearItem("Robe", 100, "👘", weight_lb=4),
    GearItem("Rope", 100, "🪢", weight_lb=5),
    GearItem("Sack", 1, "🎒", weight_lb=0.5),
    GearItem("Scholar's Pack", 4000, "🎒"),
    GearItem("Shovel", 200, "⛏️", weight_lb=5),
    GearItem("Signal Whistle", 5, "📯"),
    GearItem(
        "Spikes, Iron",
        100,
        "⚓",
        unit_name="spike",
        value_units=10,
        weight_lb=_stacked_weight("Spikes, Iron")[0],
        weight_units=_stacked_weight("Spikes, Iron")[1],
    ),
    GearItem("Spyglass", 100000, "🔭", weight_lb=1),
    GearItem("String", 10, "🧵"),
    GearItem("Tent", 200, "⛺", weight_lb=20),
    GearItem("Tinderbox", 50, "🔥", weight_lb=1),
    GearItem("Torch", 1, "🔦", weight_lb=1),
    GearItem("Vial", 100, "🧪"),
    GearItem("Waterskin", 20, "💧", weight_lb=5),
]

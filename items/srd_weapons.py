"""SRD weapon numbers for the items a club seeds.

Source: SRD 5.2.1 Weapons table (page 91) and SRD 5.1 Weapons table (pages 65-66), keyed by
the app's item names. ``SRD_WEAPONS_2024`` is the 2024 table. ``CHANGES_2014`` lists what the
2014 table does differently. Mastery is a 2024 rule, so a 2014 club gets it blank.

Net is a weapon in SRD 5.1 only. Musket and Pistol are in SRD 5.2.1 only: a 2014 club gets
their 2024 numbers without mastery. Properties are comma-joined keys in
``weapons.WEAPON_PROPERTIES`` order, as the item form writes them. Versatile damage goes in
``versatile_dice``, not in the properties.
"""

from dataclasses import dataclass, field, replace

from character_options.editions import EDITION_2014, club_edition
from items import enchanting
from items.models import Item
from items.rarity import BANDS, EVERYDAY


@dataclass(frozen=True)
class Weapon:
    category: str
    damage_dice: str
    damage_type: str
    properties: str
    range_normal_ft: int | None
    range_long_ft: int | None
    versatile_dice: str
    mastery: str


SRD_WEAPONS_2024: dict[str, Weapon] = {
    "Club": Weapon("simple_melee", "1d4", "bludgeoning", "light", None, None, "", "slow"),
    "Dagger": Weapon("simple_melee", "1d4", "piercing", "finesse,light,thrown", 20, 60, "", "nick"),
    "Greatclub": Weapon("simple_melee", "1d8", "bludgeoning", "two_handed", None, None, "", "push"),
    "Handaxe": Weapon("simple_melee", "1d6", "slashing", "light,thrown", 20, 60, "", "vex"),
    "Javelin": Weapon("simple_melee", "1d6", "piercing", "thrown", 30, 120, "", "slow"),
    "Light Hammer": Weapon(
        "simple_melee", "1d4", "bludgeoning", "light,thrown", 20, 60, "", "nick"
    ),
    "Mace": Weapon("simple_melee", "1d6", "bludgeoning", "", None, None, "", "sap"),
    "Quarterstaff": Weapon("simple_melee", "1d6", "bludgeoning", "", None, None, "1d8", "topple"),
    "Sickle": Weapon("simple_melee", "1d4", "slashing", "light", None, None, "", "nick"),
    "Spear": Weapon("simple_melee", "1d6", "piercing", "thrown", 20, 60, "1d8", "sap"),
    "Dart": Weapon("simple_ranged", "1d4", "piercing", "finesse,thrown", 20, 60, "", "vex"),
    "Light Crossbow": Weapon(
        "simple_ranged", "1d8", "piercing", "ammunition,loading,two_handed", 80, 320, "", "slow"
    ),
    "Shortbow": Weapon(
        "simple_ranged", "1d6", "piercing", "ammunition,two_handed", 80, 320, "", "vex"
    ),
    "Sling": Weapon("simple_ranged", "1d4", "bludgeoning", "ammunition", 30, 120, "", "slow"),
    "Battleaxe": Weapon("martial_melee", "1d8", "slashing", "", None, None, "1d10", "topple"),
    "Flail": Weapon("martial_melee", "1d8", "bludgeoning", "", None, None, "", "sap"),
    "Glaive": Weapon(
        "martial_melee", "1d10", "slashing", "heavy,reach,two_handed", None, None, "", "graze"
    ),
    "Greataxe": Weapon(
        "martial_melee", "1d12", "slashing", "heavy,two_handed", None, None, "", "cleave"
    ),
    "Greatsword": Weapon(
        "martial_melee", "2d6", "slashing", "heavy,two_handed", None, None, "", "graze"
    ),
    "Halberd": Weapon(
        "martial_melee", "1d10", "slashing", "heavy,reach,two_handed", None, None, "", "cleave"
    ),
    "Lance": Weapon(
        "martial_melee", "1d10", "piercing", "heavy,reach,two_handed", None, None, "", "topple"
    ),
    "Longsword": Weapon("martial_melee", "1d8", "slashing", "", None, None, "1d10", "sap"),
    "Maul": Weapon(
        "martial_melee", "2d6", "bludgeoning", "heavy,two_handed", None, None, "", "topple"
    ),
    "Morningstar": Weapon("martial_melee", "1d8", "piercing", "", None, None, "", "sap"),
    "Pike": Weapon(
        "martial_melee", "1d10", "piercing", "heavy,reach,two_handed", None, None, "", "push"
    ),
    "Rapier": Weapon("martial_melee", "1d8", "piercing", "finesse", None, None, "", "vex"),
    "Scimitar": Weapon("martial_melee", "1d6", "slashing", "finesse,light", None, None, "", "nick"),
    "Shortsword": Weapon(
        "martial_melee", "1d6", "piercing", "finesse,light", None, None, "", "vex"
    ),
    "Trident": Weapon("martial_melee", "1d8", "piercing", "thrown", 20, 60, "1d10", "topple"),
    "Warhammer": Weapon("martial_melee", "1d8", "bludgeoning", "", None, None, "1d10", "push"),
    "War Pick": Weapon("martial_melee", "1d8", "piercing", "", None, None, "1d10", "sap"),
    "Whip": Weapon("martial_melee", "1d4", "slashing", "finesse,reach", None, None, "", "slow"),
    "Blowgun": Weapon("martial_ranged", "1", "piercing", "ammunition,loading", 25, 100, "", "vex"),
    "Hand Crossbow": Weapon(
        "martial_ranged", "1d6", "piercing", "ammunition,light,loading", 30, 120, "", "vex"
    ),
    "Heavy Crossbow": Weapon(
        "martial_ranged",
        "1d10",
        "piercing",
        "ammunition,heavy,loading,two_handed",
        100,
        400,
        "",
        "push",
    ),
    "Longbow": Weapon(
        "martial_ranged", "1d8", "piercing", "ammunition,heavy,two_handed", 150, 600, "", "slow"
    ),
    "Musket": Weapon(
        "martial_ranged", "1d12", "piercing", "ammunition,loading,two_handed", 40, 120, "", "slow"
    ),
    "Pistol": Weapon("martial_ranged", "1d10", "piercing", "ammunition,loading", 30, 90, "", "vex"),
}

CHANGES_2014: dict[str, Weapon] = {
    "Lance": Weapon("martial_melee", "1d12", "piercing", "reach,special", None, None, "", ""),
    "Trident": Weapon("martial_melee", "1d6", "piercing", "thrown", 20, 60, "1d8", ""),
    "War Pick": Weapon("martial_melee", "1d8", "piercing", "", None, None, "", ""),
    "Net": Weapon("martial_ranged", "", "", "special,thrown", 5, 15, "", ""),
}

_FIELDS = (
    "weapon_category",
    "damage_dice",
    "damage_type",
    "versatile_dice",
    "weapon_properties",
    "range_normal_ft",
    "range_long_ft",
    "mastery",
)


# The SRD weapons no starting kit holds: name -> (value in cp, weight in lb or None).
# Prices and weights are the same in SRD 5.1 and SRD 5.2.1.
MISSING_WEAPON_PRICES: dict[str, tuple[int, int | None]] = {
    "Greatclub": (20, 10),
    "Light Hammer": (200, 2),
    "Sling": (10, None),
    "Glaive": (2000, 6),
    "Halberd": (2000, 6),
    "Lance": (1000, 6),
    "Maul": (1000, 10),
    "Morningstar": (1500, 4),
    "Pike": (500, 18),
    "Trident": (500, 4),
    "War Pick": (500, 2),
    "Whip": (200, 3),
    "Blowgun": (1000, 1),
    "Hand Crossbow": (7500, 3),
    "Heavy Crossbow": (5000, 18),
    "Musket": (50000, 10),
    "Pistol": (25000, 3),
}
_FIREARMS = ("Musket", "Pistol")


def _symbol(name, weapon):
    if name in _FIREARMS:
        return "🔫"
    return "🏹" if weapon.category.endswith("ranged") else "⚔️"


def _everyday_band(value_cp):
    for key in EVERYDAY:
        low, high, _text, _examples = BANDS[key]
        if value_cp >= low and (high is None or value_cp <= high):
            return key
    return ""


@dataclass
class WeaponSeedResult:
    """Names of the items created, the items filled and the items kept as they were."""

    created: list[str] = field(default_factory=list)
    filled: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)


def srd_weapons(edition) -> dict[str, Weapon]:
    """Return the weapon table for an edition."""
    if edition != EDITION_2014:
        return SRD_WEAPONS_2024
    table = {name: replace(w, mastery="") for name, w in SRD_WEAPONS_2024.items()}
    table.update(CHANGES_2014)
    return table


def seed_srd_weapons(club) -> WeaponSeedResult:
    """Fill weapon data on a club's items whose name matches an SRD name exactly.

    A row is filled only when all weapon fields are blank. Any other matching row is
    reported as kept. Generated (enchanted) rows are skipped, then synced from their base.
    An SRD weapon that no starting kit holds is created when the club has no item of that
    name (compared without case, retired rows included). It ignores the plan item limit.
    """
    table = srd_weapons(club_edition(club))
    result = WeaponSeedResult()
    have = {n.lower() for n in Item.objects.filter(club=club).values_list("name", flat=True)}
    new_items = []
    for name, (value_cp, weight_lb) in MISSING_WEAPON_PRICES.items():
        if name.lower() in have:
            continue
        data = table[name]
        new_items.append(
            Item(
                club=club,
                name=name,
                symbol=_symbol(name, data),
                rarity=_everyday_band(value_cp),
                magic_type="",
                value_cp=value_cp,
                weight_hundredth_lb=None if weight_lb is None else weight_lb * 100,
                is_srd=True,
                weapon_category=data.category,
                damage_dice=data.damage_dice,
                damage_type=data.damage_type,
                versatile_dice=data.versatile_dice,
                weapon_properties=data.properties,
                range_normal_ft=data.range_normal_ft,
                range_long_ft=data.range_long_ft,
                mastery=data.mastery,
            )
        )
        result.created.append(name)
    Item.objects.bulk_create(new_items)
    changed = []
    items = Item.objects.filter(club=club, name__in=table, enchantment__isnull=True)
    for item in items.order_by("name", "pk"):
        if any(getattr(item, name) not in ("", None) for name in _FIELDS):
            result.kept.append(item.name)
            continue
        data = table[item.name]
        item.weapon_category = data.category
        item.damage_dice = data.damage_dice
        item.damage_type = data.damage_type
        item.versatile_dice = data.versatile_dice
        item.weapon_properties = data.properties
        item.range_normal_ft = data.range_normal_ft
        item.range_long_ft = data.range_long_ft
        item.mastery = data.mastery
        changed.append(item)
        result.filled.append(item.name)
    if changed:
        Item.objects.bulk_update(changed, list(_FIELDS))
        for item in changed:
            if item.generated_items.exists():
                enchanting.sync_generated_items(base=item)
    return result

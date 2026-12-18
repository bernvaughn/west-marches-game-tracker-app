"""SRD armor and shield numbers for the items a club seeds.

Source: SRD 5.2.1 Armor table (page 92) and SRD 5.1 Armor table (page 64). The numbers
are the same in both. Each value is ``(base AC, Dexterity rule, AC bonus)``.

"Wooden Shield" is not an SRD name. The 2014 Druid starting kit seeds it, so it gets the
Shield's +2. "Leather", "Hide", "Splint" and "Plate" are left out on purpose: those names
also mean trade goods or tools, and an exact match could fill the wrong item.
"""

from dataclasses import dataclass, field

from items.models import Item

_LIGHT = "full"
_MEDIUM = "max2"
_HEAVY = "none"

SRD_ARMOR: dict[str, tuple[int | None, str, int | None]] = {
    "Padded Armor": (11, _LIGHT, None),
    "Padded": (11, _LIGHT, None),
    "Leather Armor": (11, _LIGHT, None),
    "Studded Leather Armor": (12, _LIGHT, None),
    "Studded Leather": (12, _LIGHT, None),
    "Hide Armor": (12, _MEDIUM, None),
    "Chain Shirt": (13, _MEDIUM, None),
    "Scale Mail": (14, _MEDIUM, None),
    "Breastplate": (14, _MEDIUM, None),
    "Half Plate Armor": (15, _MEDIUM, None),
    "Half Plate": (15, _MEDIUM, None),
    "Ring Mail": (14, _HEAVY, None),
    "Chain Mail": (16, _HEAVY, None),
    "Splint Armor": (17, _HEAVY, None),
    "Plate Armor": (18, _HEAVY, None),
    "Shield": (None, "", 2),
    "Wooden Shield": (None, "", 2),
}


@dataclass
class ArmorSeedResult:
    """Names of the items filled and the items kept as they were."""

    filled: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)


def seed_srd_armor(club) -> ArmorSeedResult:
    """Fill armor data on a club's items whose name matches an SRD name exactly.

    A row is filled only when its base AC, Dexterity rule and AC bonus are all blank.
    Any other matching row is reported as kept. No item is created.
    """
    result = ArmorSeedResult()
    changed = []
    for item in Item.objects.filter(club=club, name__in=SRD_ARMOR).order_by("name", "pk"):
        if item.armor_base_ac is not None or item.armor_dex or item.ac_bonus is not None:
            result.kept.append(item.name)
            continue
        item.armor_base_ac, item.armor_dex, item.ac_bonus = SRD_ARMOR[item.name]
        changed.append(item)
        result.filled.append(item.name)
    if changed:
        Item.objects.bulk_update(changed, ["armor_base_ac", "armor_dex", "ac_bonus"])
    return result

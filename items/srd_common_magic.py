"""SRD 5.2.1 Common magic items for a club's catalogue.

Source: SRD 5.2.1 (official PDF, read as text), Magic Items chapter.
Only three items have the Common rarity and a fixed name:

- Potion of Healing: page 95 (gear table: 1/2 lb., 50 GP), page 97 and page 236.
- Potion of Climbing: page 235.
- Bead of Nourishment: page 213.

Spell Scroll (Cantrip) and Spell Scroll (Level 1) are also Common. They are not seeded
here: ``items/spell_scrolls.py`` already imports one scroll per spell.

Price: the Potion of Healing costs 50 GP in the SRD. The SRD sets a Common item at
100 GP and halves it for a consumable (page 206), so the other two cost 50 GP as well.
Weight: only the Potion of Healing has an SRD weight. The other two stay blank.

The seeder creates missing names only. It never changes an existing item, and it adds
nothing to a shop.
"""

from dataclasses import dataclass, field

from items.magic_types import MagicType
from items.models import Item
from items.rarity import Rarity


@dataclass(frozen=True)
class CommonMagicItem:
    name: str
    value_cp: int
    symbol: str
    magic_type: str
    weight_hundredth_lb: int | None
    description: str
    details: str


SRD_COMMON_MAGIC: tuple[CommonMagicItem, ...] = (
    CommonMagicItem(
        name="Potion of Healing",
        value_cp=5000,
        symbol="🧪",
        magic_type=MagicType.POTION,
        weight_hundredth_lb=50,
        description="A vial of magical red fluid that glimmers when agitated.",
        details=(
            "As a Bonus Action, you can drink this potion or administer it to another "
            "creature within 5 feet of yourself. The creature that drinks the magical red "
            "fluid in this vial regains 2d4 + 2 Hit Points."
        ),
    ),
    CommonMagicItem(
        name="Potion of Climbing",
        value_cp=5000,
        symbol="🧪",
        magic_type=MagicType.POTION,
        weight_hundredth_lb=None,
        description="A potion in brown, silver and gray layers, like bands of stone.",
        details=(
            "When you drink this potion, you gain a Climb Speed equal to your Speed for "
            "1 hour. During this time, you have Advantage on Strength (Athletics) checks "
            "to climb."
        ),
    ),
    CommonMagicItem(
        name="Bead of Nourishment",
        value_cp=5000,
        symbol="🔵",
        magic_type=MagicType.WONDROUS,
        weight_hundredth_lb=None,
        description="A flavorless, gelatinous bead.",
        details=(
            "This flavorless, gelatinous bead dissolves on your tongue and provides as "
            "much nourishment as 1 day of Rations."
        ),
    ),
)


@dataclass
class CommonMagicSeedResult:
    created: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)


def seed_srd_common_magic(club) -> CommonMagicSeedResult:
    """Create the SRD Common magic items the club lacks. Matches names in any case."""
    existing = {
        name.lower() for name in Item.objects.filter(club=club).values_list("name", flat=True)
    }
    result = CommonMagicSeedResult()
    to_create = []
    for row in SRD_COMMON_MAGIC:
        if row.name.lower() in existing:
            result.kept.append(row.name)
            continue
        result.created.append(row.name)
        to_create.append(
            Item(
                club=club,
                name=row.name,
                description=row.description,
                details=row.details,
                rarity=Rarity.COMMON,
                magic_type=row.magic_type,
                value_cp=row.value_cp,
                weight_hundredth_lb=row.weight_hundredth_lb,
                symbol=row.symbol,
                is_srd=True,
            )
        )
    Item.objects.bulk_create(to_create)
    return result

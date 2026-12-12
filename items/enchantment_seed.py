"""Enchantment seed data and seeder.

This module holds the owner's example enchantment table (U216) and the
``seed_club_enchantments`` function that creates missing enchantments and
any tags they need for a club. It matches by lower-case name and never
renames or removes an admin's enchantment or tag. It is idempotent: a
second run creates nothing new.
"""

from dataclasses import dataclass, field
from typing import List, Tuple

from items.models import Enchantment, ItemTag
from items.tags import seed_club_tags


@dataclass(frozen=True)
class ExampleEnchantment:
    """One row of the example enchantment table."""

    name_pattern: str
    rarity: str
    flat_cp: int
    tags_added: Tuple[str, ...] = ()
    tags_removed: Tuple[str, ...] = ()
    require_all: Tuple[str, ...] = ()
    require_any: Tuple[str, ...] = ()
    require_none: Tuple[str, ...] = ()
    cannot_be_removed: bool = False
    choice_label: str = ""
    choices: Tuple[str, ...] = ()


# The U216 table lists "{base} +1" four times (weapon, armor, shield,
# ammunition), and the same for +2 and +3. ``Enchantment`` has a unique
# constraint on lower-case ``name_pattern`` per club, so we seed ONE row per
# bonus with ``require_any`` covering all four kinds. That keeps the
# eligibility the same as the table while leaving 13 rows: three bonus rows
# plus ten named ones.
EXAMPLE_ENCHANTMENTS: Tuple[ExampleEnchantment, ...] = (
    ExampleEnchantment(
        name_pattern="{base} +1",
        rarity="uncommon",
        flat_cp=10_000,
        tags_added=("+1",),
        require_any=("weapon", "armor", "shield", "ammunition"),
    ),
    ExampleEnchantment(
        name_pattern="{base} +2",
        rarity="rare",
        flat_cp=50_000,
        tags_added=("+2",),
        require_any=("weapon", "armor", "shield", "ammunition"),
    ),
    ExampleEnchantment(
        name_pattern="{base} +3",
        rarity="very_rare",
        flat_cp=200_000,
        tags_added=("+3",),
        require_any=("weapon", "armor", "shield", "ammunition"),
    ),
    ExampleEnchantment(
        name_pattern="Mithral {base}",
        rarity="uncommon",
        flat_cp=50_000,
        tags_added=("mithral",),
        tags_removed=("metal",),
        require_all=("armor", "metal"),
        require_any=("medium", "heavy"),
        require_none=("shield",),
    ),
    ExampleEnchantment(
        name_pattern="Adamantine {base}",
        rarity="uncommon",
        flat_cp=50_000,
        tags_added=("adamantine",),
        tags_removed=("metal",),
        require_all=("armor", "metal"),
    ),
    ExampleEnchantment(
        name_pattern="{base} of Warning",
        rarity="uncommon",
        flat_cp=50_000,
        tags_added=("warning",),
        require_all=("weapon",),
    ),
    ExampleEnchantment(
        name_pattern="{base} of Wounding",
        rarity="rare",
        flat_cp=200_000,
        tags_added=("wounding",),
        require_all=("weapon",),
    ),
    ExampleEnchantment(
        name_pattern="{base} of Vicious",
        rarity="rare",
        flat_cp=200_000,
        tags_added=("vicious",),
        require_all=("weapon",),
    ),
    ExampleEnchantment(
        name_pattern="{base} of Giant Slaying",
        rarity="rare",
        flat_cp=200_000,
        tags_added=("giant_slayer",),
        require_all=("weapon",),
    ),
    ExampleEnchantment(
        name_pattern="{base} of Dragon Slaying",
        rarity="rare",
        flat_cp=200_000,
        tags_added=("dragon_slayer",),
        require_all=("weapon",),
    ),
    ExampleEnchantment(
        name_pattern="Flame Tongue {base}",
        rarity="rare",
        flat_cp=200_000,
        tags_added=("flame_tongue",),
        require_all=("weapon", "metal"),
    ),
    ExampleEnchantment(
        name_pattern="{base} of Resistance",
        rarity="rare",
        flat_cp=200_000,
        tags_added=("resistance",),
        require_all=("armor",),
        choice_label="Resistance type",
        choices=(
            "Acid",
            "Cold",
            "Fire",
            "Force",
            "Lightning",
            "Necrotic",
            "Poison",
            "Psychic",
            "Radiant",
            "Thunder",
        ),
    ),
    ExampleEnchantment(
        name_pattern="{base} of the Berserker",
        rarity="rare",
        flat_cp=200_000,
        tags_added=("cursed",),
        require_all=("weapon",),
        cannot_be_removed=True,
    ),
)


@dataclass
class EnchantmentSeedResult:
    """Outcome of :func:`seed_club_enchantments`."""

    enchantments_created: List[str] = field(default_factory=list)
    already_present: List[str] = field(default_factory=list)
    tags_created: List[str] = field(default_factory=list)


def _needed_tag_names() -> set:
    """All tag names referenced by the example table."""

    names: set = set()
    for ex in EXAMPLE_ENCHANTMENTS:
        names.update(ex.tags_added)
        names.update(ex.tags_removed)
        names.update(ex.require_all)
        names.update(ex.require_any)
        names.update(ex.require_none)
    return names


def seed_club_enchantments(club) -> EnchantmentSeedResult:
    """Create missing example enchantments and any tags they need for ``club``.

    Steps:

    1. Call :func:`items.tags.seed_club_tags` so the ten SRD tags exist.
    2. Create any further tag the table needs, matching by lower-case name
       and reusing retired or renamed tags rather than duplicating them.
    3. Create each example enchantment whose lower-case ``name_pattern`` is
       not already present (including retired rows), and set its five tag
       sets. Existing rows are left untouched.

    The function opens no transaction; the caller owns it, like
    :func:`items.tags.seed_club_tags`. Idempotent: a second run returns
    empty lists.
    """

    result = EnchantmentSeedResult()

    # 1. SRD tags (weapon, sword, ...) in case an old club lacks them.
    result.tags_created.extend(seed_club_tags(club))

    # 2. Map every existing club tag by lower-case name, including retired.
    tag_by_lower = {
        name.lower(): tag
        for name, tag in ItemTag.objects.filter(club=club).values_list("name", "id")
    }
    # Re-fetch objects for the ids we need.
    tag_by_lower = {
        tag.name.lower(): tag for tag in ItemTag.objects.filter(club=club)
    }

    for tag_name in sorted(_needed_tag_names()):
        if tag_name.lower() not in tag_by_lower:
            tag = ItemTag.objects.create(club=club, name=tag_name)
            tag_by_lower[tag.name.lower()] = tag
            result.tags_created.append(tag.name)

    # 3. Existing enchantment patterns (lower-case), including retired.
    existing_patterns = {
        pattern.lower()
        for pattern in Enchantment.objects.filter(club=club).values_list("name_pattern", flat=True)
    }

    def tags_for(names):
        return [tag_by_lower[n.lower()] for n in names if n.lower() in tag_by_lower]

    for ex in EXAMPLE_ENCHANTMENTS:
        key = ex.name_pattern.lower()
        if key in existing_patterns:
            result.already_present.append(ex.name_pattern)
            continue
        enchantment = Enchantment(
            club=club,
            name_pattern=ex.name_pattern,
            flat_cp=ex.flat_cp,
            rarity=ex.rarity,
            cannot_be_removed=ex.cannot_be_removed,
            choice_label=ex.choice_label,
            choices=list(ex.choices),
        )
        enchantment.full_clean()
        enchantment.save()
        enchantment.tags_added.set(tags_for(ex.tags_added))
        enchantment.tags_removed.set(tags_for(ex.tags_removed))
        enchantment.require_all.set(tags_for(ex.require_all))
        enchantment.require_any.set(tags_for(ex.require_any))
        enchantment.require_none.set(tags_for(ex.require_none))
        result.enchantments_created.append(ex.name_pattern)
        existing_patterns.add(key)

    return result

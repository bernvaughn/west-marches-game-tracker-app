"""Enchantment seed data and seeder.

This module contains the example enchantment table (U216) and the
`seed_club_enchantments` function that creates missing enchantments and
their required tags for a club. It is idempotent: a second run creates
nothing new.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple, Set

from items.models import Enchantment, ItemTag
from items.tags import seed_club_tags


@dataclass(frozen=True)
class ExampleEnchantment:
    """Frozen example enchantment row from the U216 table."""
    name_pattern: str
    rarity: str
    flat_cp: int
    tags_added: Tuple[str, ...]
    tags_removed: Tuple[str, ...]
    require_all: Tuple[str, ...]
    require_any: Tuple[str, ...]
    require_none: Tuple[str, ...]
    cannot_be_removed: bool
    choice_label: str
    choices: Tuple[str, ...]


# 13 rows based on the U216 table, merging repeated +N rows into one per bonus.
EXAMPLE_ENCHANTMENTS: Tuple[ExampleEnchantment, ...] = (
    # {base} +1/+2/+3: any of weapon, armor, shield, ammunition
    ExampleEnchantment(
        name_pattern="{base} +1",
        rarity="uncommon",
        flat_cp=100,
        tags_added=("+1",),
        tags_removed=(),
        require_all=(),
        require_any=("weapon", "armor", "shield", "ammunition"),
        require_none=(),
        cannot_be_removed=False,
        choice_label="",
        choices=(),
    ),
    ExampleEnchantment(
        name_pattern="{base} +2",
        rarity="rare",
        flat_cp=500,
        tags_added=("+2",),
        tags_removed=(),
        require_all=(),
        require_any=("weapon", "armor", "shield", "ammunition"),
        require_none=(),
        cannot_be_removed=False,
        choice_label="",
        choices=(),
    ),
    ExampleEnchantment(
        name_pattern="{base} +3",
        rarity="very rare",
        flat_cp=2000,
        tags_added=("+3",),
        tags_removed=(),
        require_all=(),
        require_any=("weapon", "armor", "shield", "ammunition"),
        require_none=(),
        cannot_be_removed=False,
        choice_label="",
        choices=(),
    ),
    # Mithral {base}: adds mithral, removes metal; all of armor, metal; any of medium, heavy; none of shield
    ExampleEnchantment(
        name_pattern="Mithral {base}",
        rarity="uncommon",
        flat_cp=500,
        tags_added=("mithral",),
        tags_removed=("metal",),
        require_all=("armor", "metal"),
        require_any=("medium", "heavy"),
        require_none=("shield",),
        cannot_be_removed=False,
        choice_label="",
        choices=(),
    ),
    # Adamantine {base}: adds adamantine, removes metal; all of armor, metal
    ExampleEnchantment(
        name_pattern="Adamantine {base}",
        rarity="rare",
        flat_cp=500,
        tags_added=("adamantine",),
        tags_removed=("metal",),
        require_all=("armor", "metal"),
        require_any=(),
        require_none=(),
        cannot_be_removed=False,
        choice_label="",
        choices=(),
    ),
    # {base} of Warning (warning), {base} of Wounding (wounding), {base} of Vicious (vicious), {base} of Giant Slaying (giant_slayer), {base} of Dragon Slaying (dragon_slayer): all of weapon
    ExampleEnchantment(
        name_pattern="{base} of Warning",
        rarity="uncommon",
        flat_cp=500,
        tags_added=("warning",),
        tags_removed=(),
        require_all=(),
        require_any=(),
        require_none=(),
        cannot_be_removed=False,
        choice_label="",
        choices=(),
    ),
    ExampleEnchantment(
        name_pattern="{base} of Wounding",
        rarity="uncommon",
        flat_cp=500,
        tags_added=("wounding",),
        tags_removed=(),
        require_all=(),
        require_any=(),
        require_none=(),
        cannot_be_removed=False,
        choice_label="",
        choices=(),
    ),
    ExampleEnchantment(
        name_pattern="{base} of Vicious",
        rarity="uncommon",
        flat_cp=500,
        tags_added=("vicious",),
        tags_removed=(),
        require_all=(),
        require_any=(),
        require_none=(),
        cannot_be_removed=False,
        choice_label="",
        choices=(),
    ),
    ExampleEnchantment(
        name_pattern="{base} of Giant Slaying",
        rarity="rare",
        flat_cp=2000,
        tags_added=("giant_slayer",),
        tags_removed=(),
        require_all=(),
        require_any=(),
        require_none=(),
        cannot_be_removed=False,
        choice_label="",
        choices=(),
    ),
    ExampleEnchantment(
        name_pattern="{base} of Dragon Slaying",
        rarity="rare",
        flat_cp=2000,
        tags_added=("dragon_slayer",),
        tags_removed=(),
        require_all=(),
        require_any=(),
        require_none=(),
        cannot_be_removed=False,
        choice_label="",
        choices=(),
    ),
    # Flame Tongue {base} (flame_tongue): all of weapon, metal
    ExampleEnchantment(
        name_pattern="Flame Tongue {base}",
        rarity="rare",
        flat_cp=2000,
        tags_added=("flame_tongue",),
        tags_removed=(),
        require_all=("weapon", "metal"),
        require_any=(),
        require_none=(),
        cannot_be_removed=False,
        choice_label="",
        choices=(),
    ),
    # {base} of Resistance (resistance): all of armor; choice_label="Resistance type", choices = list of damage types
    ExampleEnchantment(
        name_pattern="{base} of Resistance",
        rarity="rare",
        flat_cp=2000,
        tags_added=("resistance",),
        tags_removed=(),
        require_all=("armor",),
        require_any=(),
        require_none=(),
        cannot_be_removed=False,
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
    # {base} of the Berserker (cursed): all of weapon; cannot_be_removed=True
    ExampleEnchantment(
        name_pattern="{base} of the Berserker",
        rarity="rare",
        flat_cp=2000,
        tags_added=("cursed",),
        tags_removed=(),
        require_all=("weapon",),
        require_any=(),
        require_none=(),
        cannot_be_removed=True,
        choice_label="",
        choices=(),
    ),
)


class EnchantmentSeedResult:
    """Result of seeding enchantments for a club."""

    enchantments_created: List[str]
    already_present: List[str]
    tags_created: List[str]


def seed_club_enchantments(club) -> EnchantmentSeedResult:
    """Create missing enchantments and their required tags for ``club``.

    This function is idempotent: a second run creates nothing new.

    Steps:
    1. Ensure all SRD tags exist for the club (via `seed_club_tags`).
    2. Build a mapping of lower-case enchantment name pattern to tag sets
       from all club tags (including retired tags).
    3. For each missing example enchantment row, create the Enchantment
       object and set its tag sets via ``set()``.
    4. Return counts of created enchantments, already present enchantments,
       and tags created.

    The function does not wrap changes in a transaction; the caller owns
    the transaction (as with `seed_club_tags`).
    """
    # 1. Ensure all SRD tags exist for this club.
    tags_created = seed_club_tags(club)

    # 2. Build a mapping of lower-case enchantment name pattern to the set of
    #    tag names that the club already has (including retired tags).
    club_tag_names: Set[str] = set()
    for tag in ItemTag.objects.filter(club=club):
        club_tag_names.add(tag.name.lower())

    # 3. Build the set of existing enchantment name patterns (lower-case).
    existing_patterns: Set[str] = {
        p.lower()
        for p in Enchantment.objects.filter(club=club).values_list("name_pattern", flat=True)
    }

    # 4. Prepare result containers.
    enchantments_created: List[str] = []
    already_present: List[str] = []
    tags_created: List[str] = []

    # 5. Iterate over all example enchantments.
    for ex in EXAMPLE_ENCHANTMENTS:
        # Check if this enchantment already exists for this club.
        already_exists = Enchantment.objects.filter(club=club, name_pattern=ex.name_pattern).exists()
        if already_exists:
            already_present.append(ex.name_pattern)
            continue

        # 6. Create the enchantment.
        enchantment = Enchantment.objects.create(
            club=club,
            name_pattern=ex.name_pattern,
            rarity=ex.rarity,
            flat_cp=ex.flat_cp,
            description="",  # TODO: populate from table if needed
            traits="",  # TODO: populate from table if needed
            gm_details="",  # TODO: populate from table if needed
            no_starting_equipment=ex.cannot_be_removed,
            retired=False,
            choice_label=ex.choice_label,
            choices=ex.choices,
        )
        enchantments_created.append(ex.name_pattern)

        # 7. Set the tag sets.
        #    tags_added
        for tag_name in ex.tags_added:
            tag_lower = tag_name.lower()
            if tag_lower not in club_tag_names:
                # Ensure the tag exists; create it if missing.
                tag = ItemTag.objects.get_or_create(club=club, name=tag_name)[0]
                enchantment.tags_added.add(tag)
                tags_created.append(tag_name)

        #    tags_removed
        for tag_name in ex.tags_removed:
            tag_lower = tag_name.lower()
            if tag_lower in club_tag_names:
                tag = ItemTag.objects.get(club=club, name=tag_name)
                enchantment.tags_removed.add(tag)

        #    require_all
        for tag_name in ex.require_all:
            tag_lower = tag_name.lower()
            if tag_lower in club_tag_names:
                tag = ItemTag.objects.get(club=club, name=tag_name)
                enchantment.require_all.add(tag)

        #    require_any
        for tag_name in ex.require_any:
            tag_lower = tag_name.lower()
            if tag_lower in club_tag_names:
                tag = ItemTag.objects.get(club=club, name=tag_name)
                enchantment.require_any.add(tag)

        #    require_none
        for tag_name in ex.require_none:
            tag_lower = tag_name.lower()
            if tag_lower in club_tag_names:
                tag = ItemTag.objects.get(club=club, name=tag_name)
                enchantment.require_none.add(tag)

    return EnchantmentSeedResult(
        enchantments_created=enchantments_created,
        already_present=already_present,
        tags_created=tags_created,
    )
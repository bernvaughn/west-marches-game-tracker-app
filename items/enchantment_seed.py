"""Enchantment seed data and seeder.

This module holds the owner's example enchantment table (U216) and the
``seed_club_enchantments`` function that creates missing enchantments and
any tags they need for a club. It matches by lower-case name and never
renames or removes an admin's enchantment or tag. It is idempotent: a
second run creates nothing new.
"""

from dataclasses import dataclass, field

from items.models import Enchantment, ItemTag, normalize_tag_name
from items.tags import seed_club_tags


@dataclass(frozen=True)
class ExampleEnchantment:
    """One row of the example enchantment table."""

    name_pattern: str
    rarity: str
    flat_cp: int
    tags_added: tuple[str, ...] = ()
    tags_removed: tuple[str, ...] = ()
    require_all: tuple[str, ...] = ()
    require_any: tuple[str, ...] = ()
    require_none: tuple[str, ...] = ()
    cannot_be_removed: bool = False
    choice_label: str = ""
    choices: tuple[str, ...] = ()


# The U216 table lists "{base} +1" four times (weapon, armor, shield,
# ammunition), and the same for +2 and +3. ``Enchantment`` has a unique
# constraint on lower-case ``name_pattern`` per club, so we seed ONE row per
# bonus with ``require_any`` covering all four kinds. That keeps the
# eligibility the same as the table while leaving 13 rows: three bonus rows
# plus ten named ones.
EXAMPLE_ENCHANTMENTS: tuple[ExampleEnchantment, ...] = (
    ExampleEnchantment(
        name_pattern="{base} +1",
        rarity="uncommon",
        flat_cp=40_000,
        tags_added=("+1",),
        require_any=("weapon", "armor", "shield", "ammunition"),
    ),
    ExampleEnchantment(
        name_pattern="{base} +2",
        rarity="rare",
        flat_cp=150_000,
        tags_added=("+2",),
        require_any=("weapon", "armor", "shield", "ammunition"),
    ),
    ExampleEnchantment(
        name_pattern="{base} +3",
        rarity="very_rare",
        flat_cp=600_000,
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
        tags_added=("giant slayer",),
        require_all=("weapon",),
    ),
    ExampleEnchantment(
        name_pattern="{base} of Dragon Slaying",
        rarity="rare",
        flat_cp=200_000,
        tags_added=("dragon slayer",),
        require_all=("weapon",),
    ),
    ExampleEnchantment(
        name_pattern="Flame Tongue {base}",
        rarity="rare",
        flat_cp=200_000,
        tags_added=("flame tongue",),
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

    enchantments_created: list[str] = field(default_factory=list)
    already_present: list[str] = field(default_factory=list)
    tags_created: list[str] = field(default_factory=list)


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

    # 2. Map every existing club tag by normalized name, including retired.
    tag_by_lower = {normalize_tag_name(tag.name): tag for tag in ItemTag.objects.filter(club=club)}

    # 3. Existing enchantment patterns (lower-case), including retired.
    existing_patterns = {
        pattern.lower()
        for pattern in Enchantment.objects.filter(club=club).values_list("name_pattern", flat=True)
    }

    def tags_for(names):
        return [
            tag_by_lower[normalize_tag_name(n)]
            for n in names
            if normalize_tag_name(n) in tag_by_lower
        ]

    def missing_tag_names(names):
        """The names in ``names`` the club lacks, in first-seen order, normalized."""
        seen = set()
        missing = []
        for name in names:
            norm = normalize_tag_name(name)
            if norm in seen or norm in tag_by_lower:
                continue
            seen.add(norm)
            missing.append(name)
        return missing

    for ex in EXAMPLE_ENCHANTMENTS:
        key = ex.name_pattern.lower()
        if key in existing_patterns:
            result.already_present.append(ex.name_pattern)
            continue
        # Create only the tags this enchantment needs and the club lacks. A tag
        # an owner deleted stays deleted for an enchantment that already exists.
        for tag_name in missing_tag_names(
            (*ex.tags_added, *ex.tags_removed, *ex.require_all, *ex.require_any, *ex.require_none)
        ):
            tag = ItemTag.objects.create(club=club, name=tag_name)
            tag_by_lower[normalize_tag_name(tag.name)] = tag
            result.tags_created.append(tag.name)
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

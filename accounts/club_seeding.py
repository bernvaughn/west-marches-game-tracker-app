"""Orchestration of the per-club seeders run when a new club is created.

The seeders here are importable as module-level names of this module so
tests can monkeypatch ``accounts.club_seeding.<name>``.
"""

from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from items.enchanting import generated_sync_paused
from items.enchantment_seed import seed_club_enchantments
from items.models import Item
from items.srd_armor import seed_srd_armor
from items.srd_common_magic import seed_srd_common_magic
from items.srd_tags import tag_srd_items
from items.srd_weapons import seed_srd_weapons
from items.tags import seed_club_tags
from map.xp import copy_default_xp_table
from play_sessions.models import NEW_CLUB_AWARD_POINTS, SessionSettings
from shops.department_seed import seed_general_store_departments
from shops.seeding import seed_default_general_store
from spells.srd_seed import seed_srd_feature_spells, seed_srd_spells
from starting_equipment.seeding import seed_default_starting_equipment


def seed_new_club(club) -> dict:
    """Seed a brand-new club with the data it needs to be usable on day one.

    Runs, in order:

    1. ``copy_default_xp_table`` - the club's XP bands.
    2. ``seed_default_options`` - species, character classes, backgrounds.
    3. ``seed_srd_features`` - SRD 5.2.1 and SRD 5.1 (2014) class, species, background, subclass
       and feat features.
    3b. ``seed_srd_spells`` - the 339 SRD 5.2.1 spells with their full text and classes.
    3c. ``seed_srd_feature_spells`` - the SRD spell grants of species and subclass features.
    4. ``seed_default_starting_equipment`` - the item catalogue and the
       active "2024 D&D Default" starting-equipment template and the inactive
       "2014 D&D Default" template.
    5. ``seed_default_general_store`` - the General Store with Mabel Packwell.
       ``seed_srd_common_magic`` then adds the SRD Common magic items (catalogue only).
    6. ``seed_club_tags`` then ``tag_srd_items`` - the ten SRD item tags
       and tagged SRD items.
    7. ``seed_club_enchantments`` - example enchantments and their tags.
    8. ``seed_general_store_departments`` - the General Store's ten departments.
    9. ``seed_srd_armor`` - base AC, Dexterity rule and AC bonus on SRD armor and shields.

    10. Set the starting attendance award for the new club.

    This function opens no transaction and creates no club admin. The caller
    owns both and must call this inside its own ``transaction.atomic()``
    block, so a seed failure rolls the whole operation back.

    Args:
        club: An accounts.Club instance, already created.

    Returns:
        dict: ``{"options": <seed_default_options result>,
                 "srd_features": <SeedReport>,
                 "srd_spells": <SpellSeedReport>,
                 "srd_feature_spells": <FeatureSpellSeedReport>,
                 "starting_equipment": <SeedSummary>,
                 "general_store": <GeneralStoreSummary>,
                 "item_tags": {"tags_created": [str], "srd_items": <SrdTagResult>,
                               "enchantments": <EnchantmentSeedResult>},
                 "general_store_departments": <DepartmentSeedResult>,
                 "item_armor": <ArmorSeedResult>,
                 "item_weapons": <WeaponSeedResult>,
                "item_common_magic": <CommonMagicSeedResult>}``.
    """
    if Item.objects.filter(club=club, base_item__isnull=False).exists():
        return _seed_all(club)
    with generated_sync_paused():
        return _seed_all(club)


def _seed_all(club) -> dict:
    copy_default_xp_table(club)
    options = seed_default_options(club)
    srd_features = seed_srd_features(club)
    srd_spells = seed_srd_spells(club)
    srd_feature_spells = seed_srd_feature_spells(club)
    starting_equipment = seed_default_starting_equipment(club)
    general_store = seed_default_general_store(club, starter=True)
    common_magic = seed_srd_common_magic(club)
    item_armor = seed_srd_armor(club)
    item_weapons = seed_srd_weapons(club)
    tags_created = seed_club_tags(club)
    srd_result = tag_srd_items(club)
    enchantment_result = seed_club_enchantments(club)
    department_result = seed_general_store_departments(club)
    SessionSettings.objects.get_or_create(
        club=club, defaults={"award_points": NEW_CLUB_AWARD_POINTS}
    )
    return {
        "options": options,
        "srd_features": srd_features,
        "srd_spells": srd_spells,
        "srd_feature_spells": srd_feature_spells,
        "starting_equipment": starting_equipment,
        "general_store": general_store,
        "item_tags": {
            "tags_created": tags_created,
            "srd_items": srd_result,
            "enchantments": enchantment_result,
        },
        "general_store_departments": department_result,
        "item_armor": item_armor,
        "item_weapons": item_weapons,
        "item_common_magic": common_magic,
    }

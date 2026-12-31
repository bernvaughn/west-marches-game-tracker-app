"""The record of which catch-up commands each club has had.

``ENTRIES`` has one entry for each row of the table in ``docs/EXISTING_CLUBS.md``.
A club needs an entry when it is older than the entry's ``from_date``, has no
``ClubCatchUp`` row for the key, and passes no ``done`` check.
"""

import datetime
from collections.abc import Callable
from dataclasses import dataclass

from django.conf import settings
from django.utils import timezone

from core.models import ClubCatchUp


@dataclass(frozen=True)
class Entry:
    key: str
    command: str  # the bare management command name
    from_date: datetime.date
    label: str
    run: str  # the exact command text, with {slug}
    done: Callable | None = None


def _d(text):
    return datetime.date.fromisoformat(text)


ENTRIES = (
    Entry(
        "starting_equipment",
        "seed_starting_equipment",
        _d("2026-11-20"),
        "Item catalogue and the default starting equipment template",
        "seed_starting_equipment --club {slug}",
    ),
    Entry(
        "starting_choice_groups",
        "seed_starting_equipment",
        _d("2026-11-20"),
        "Choice groups in the starting equipment template",
        "seed_starting_equipment --club {slug} --force",
    ),
    Entry(
        "pack_containers",
        "seed_pack_containers",
        _d("2026-11-20"),
        "Openable starting packs",
        "seed_pack_containers --club {slug}",
    ),
    Entry(
        "general_store",
        "seed_general_store",
        _d("2026-11-20"),
        "General Store (Mabel Packwell)",
        "seed_general_store --club {slug}",
    ),
    Entry(
        "stacked_bundles",
        "convert_seeded_bundles",
        _d("2026-11-21"),
        "Stacked ammunition and bundle lines in the General Store",
        "convert_seeded_bundles --club {slug} --apply",
    ),
    Entry(
        "item_names",
        "rename_seeded_items",
        _d("2026-11-22"),
        'Clearer "Variant (Kind)" item names',
        "rename_seeded_items --club {slug} --apply",
    ),
    Entry(
        "item_weights_gear",
        "seed_item_weights",
        _d("2026-11-24"),
        "SRD weights on 15 gear items",
        "seed_item_weights --club {slug} --apply",
    ),
    Entry(
        "item_weights_all",
        "seed_item_weights",
        _d("2026-12-06"),
        "SRD weights on every seeded item that has one",
        "seed_item_weights --club {slug} --apply",
    ),
    Entry(
        "coin_bags",
        "seed_coin_bags",
        _d("2026-12-10"),
        "Coin bags for starting equipment level rows",
        "seed_coin_bags --club {slug} --apply",
    ),
    Entry(
        "item_tags",
        "seed_item_tags",
        _d("2026-12-11"),
        "Item tags (ten SRD tags and tagged SRD items)",
        "seed_item_tags --club {slug} --apply",
    ),
    Entry(
        "bundle_weights",
        "seed_item_weights",
        _d("2026-12-11"),
        "Bundle weights and corrected ammunition and gear weights",
        "seed_item_weights --club {slug} --apply",
    ),
    Entry(
        "enchantments",
        "seed_enchantments",
        _d("2026-12-12"),
        "Owner's example enchantments",
        "seed_enchantments --club {slug} --apply",
    ),
    Entry(
        "srd_features",
        "seed_srd_features",
        _d("2026-12-14"),
        "SRD 5.2.1 class, subclass, species, background and feat features",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_multiclass",
        "seed_srd_features",
        _d("2026-12-15"),
        "SRD multiclass traits",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "goliath",
        "seed_srd_features",
        _d("2026-12-15"),
        "Goliath species and its SRD features",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_2014",
        "seed_srd_features",
        _d("2026-12-15"),
        "SRD 5.1 (2014) option set",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_feature_numbers",
        "seed_srd_features",
        _d("2026-12-16"),
        "SRD feature uses, recharge and level tables",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_effects",
        "seed_srd_features",
        _d("2026-12-18"),
        "SRD feat, feature and option effects",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "rules_edition_templates",
        "seed_rules_edition_templates",
        _d("2026-12-15"),
        "2024 starting kits and the inactive 2014 template",
        "seed_rules_edition_templates --club {slug} --apply",
    ),
    Entry(
        "srd_prices_2014_kits",
        "fix_srd_prices_and_2014_kits",
        _d("2026-12-18"),
        "SRD prices for 10 tools, instruments and gaming sets, and SRD-only 2014 background kits",
        "fix_srd_prices_and_2014_kits --club {slug} --apply",
    ),
    Entry(
        "srd_quarterstaff_tools",
        "fix_srd_quarterstaff_and_tools",
        _d("2026-12-22"),
        "SRD Quarterstaff price, 13 missing SRD tools and instruments, and the full Bard and "
        "Monk kit choices",
        "fix_srd_quarterstaff_and_tools --club {slug} --apply",
    ),
    Entry(
        "srd_2014_kit_lines",
        "fix_srd_2014_kit_lines",
        _d("2026-12-22"),
        "SRD 5.1 lines on the 2014 Warlock, Ranger, Rogue and Acolyte kits",
        "fix_srd_2014_kit_lines --club {slug} --apply",
    ),
    Entry(
        "srd_kit_options",
        "fix_srd_kit_options",
        _d("2026-12-23"),
        "Full SRD kit options on the 2014 Fighter, Paladin, Cleric, Sorcerer, Warlock and Rogue "
        "and kit B on the 2024 Fighter",
        "fix_srd_kit_options --club {slug} --apply",
    ),
    Entry(
        "srd_pack_contents",
        "fix_srd_pack_contents",
        _d("2026-12-18"),
        "SRD 5.2.1 pack contents and the 1 GP Bell",
        "fix_srd_pack_contents --club {slug} --apply",
    ),
    Entry(
        "gold_options",
        "seed_gold_options",
        _d("2026-12-15"),
        "Gold instead of the starting kit on the 2024 template",
        "seed_gold_options --club {slug} --apply",
    ),
    Entry(
        "background_prompts",
        "seed_background_prompts",
        _d("2026-12-31"),
        "Idea prompts for personality traits, ideals, bonds and flaws on the 16 default "
        "backgrounds",
        "seed_background_prompts --club {slug} --apply",
    ),
    Entry(
        "subclass_choices",
        "seed_subclass_choices",
        _d("2026-12-16"),
        "Subclass choice on custom classes",
        "seed_subclass_choices --club {slug} --apply",
    ),
    Entry(
        "shop_departments",
        "seed_shop_departments",
        _d("2026-12-15"),
        "General Store departments",
        "seed_shop_departments --club {slug} --apply",
    ),
    Entry(
        "club_owner",
        "assign_club_owners",
        _d("2026-12-15"),
        "Club owner",
        "assign_club_owners --owner <email> --apply",
        done=lambda club: club.owner_id is not None,
    ),
    Entry(
        "srd_item_weights",
        "seed_item_weights",
        _d("2026-12-18"),
        "SRD weights fixed on seven items and filled on sixteen more",
        "seed_item_weights --club {slug} --apply",
    ),
    Entry(
        "srd_initiative_advantage",
        "seed_srd_features",
        _d("2026-12-18"),
        "Advantage on initiative for SRD Feral Instinct and Remarkable Athlete",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_item_armor",
        "seed_item_armor",
        _d("2026-12-18"),
        "SRD armor and shield AC numbers",
        "seed_item_armor --club {slug} --apply",
    ),
    Entry(
        "srd_item_weapons",
        "seed_item_weapons",
        _d("2026-12-20"),
        "SRD weapon damage, properties, range and category",
        "seed_item_weapons --club {slug} --apply",
    ),
    Entry(
        "srd_ac_formulas",
        "seed_srd_features",
        _d("2026-12-18"),
        "AC formulas for SRD Unarmored Defense and Draconic Resilience",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_hit_dice",
        "seed_srd_features",
        _d("2026-12-18"),
        "Hit dice on SRD classes",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_species_speeds",
        "seed_srd_features",
        _d("2026-12-20"),
        "Walking speed on SRD species",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_species_sizes",
        "seed_srd_features",
        _d("2026-12-21"),
        "Size on SRD species",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_species_appearance",
        "seed_srd_features",
        _d("2026-12-31"),
        "Usual height and weight on species",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_weapon_mastery",
        "seed_srd_features",
        _d("2026-12-21"),
        "Weapon mastery choices on SRD Weapon Mastery features",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_spells",
        "seed_srd_spells",
        _d("2026-12-19"),
        "SRD 5.2.1 spells with their full text",
        "seed_srd_spells --club {slug} --apply",
    ),
    Entry(
        "srd_feature_spells",
        "seed_srd_feature_spells",
        _d("2026-12-25"),
        "SRD spell grants on species and subclass features",
        "seed_srd_feature_spells --club {slug} --apply",
    ),
    Entry(
        "srd_spellcasting",
        "seed_srd_features",
        _d("2026-12-19"),
        "Spellcasting ability on SRD Spellcasting and Pact Magic features",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_class_pools",
        "seed_srd_features",
        _d("2026-12-20"),
        "Level-table uses and pool keys on SRD class pools",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_short_one_recharge",
        "seed_srd_features",
        _d("2026-12-20"),
        "One use back on a short rest for SRD 2024 Rage, Channel Divinity and Wild Shape",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_help_text",
        "seed_srd_features",
        _d("2026-12-23"),
        "Plain lines and rule labels on SRD fighting styles and origin feats",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_recommended_picks",
        "seed_srd_features",
        _d("2026-12-23"),
        "Good first pick on the SRD Human Versatile and Epic Boon choices",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_multiclass_weapon_training",
        "seed_srd_features",
        _d("2026-12-24"),
        "Weapon training on SRD multiclass traits and 2014 Dwarven and High Elf weapon features",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_weapon_training_2014",
        "seed_srd_features",
        _d("2026-12-24"),
        "Weapon training on the 2014 SRD class Proficiencies features",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_archery",
        "seed_srd_features",
        _d("2026-12-24"),
        "Ranged attack bonus on SRD Archery",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_weapon_training_2024",
        "seed_srd_features",
        _d("2026-12-24"),
        "Weapon training on 2024 SRD class Core Traits",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_armor_training_2024",
        "seed_srd_features",
        _d("2026-12-26"),
        "Armor and shield training on 2024 SRD class Core Traits, Protector, Warden and "
        "multiclass traits",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_armor_training_2014",
        "seed_srd_features",
        _d("2026-12-26"),
        "Armor and shield training on 2014 SRD class Proficiencies, Life Domain and "
        "multiclass traits",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_common_magic",
        "seed_srd_common_magic",
        _d("2026-12-24"),
        "SRD Common magic items (Potion of Healing, Potion of Climbing, Bead of Nourishment)",
        "seed_srd_common_magic --club {slug} --apply",
    ),
    Entry(
        "srd_weapon_catalogue",
        "seed_item_weapons",
        _d("2026-12-24"),
        "The 17 SRD weapons that no starting kit holds",
        "seed_item_weapons --club {slug} --apply",
    ),
    Entry(
        "srd_invocation_counts",
        "seed_srd_features",
        _d("2026-12-24"),
        "Eldritch Invocation picks by level on the SRD Warlock (both editions)",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_background_tools",
        "seed_srd_features",
        _d("2026-12-24"),
        "Tool proficiency on the SRD Acolyte, Criminal, Sage and Soldier backgrounds",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "american_spelling_2014_kit",
        "fix_american_spelling",
        _d("2026-12-25"),
        'American spelling ("armor") in the 2014 starting equipment template description',
        "fix_american_spelling --club {slug} --apply",
    ),
    Entry(
        "srd_permanent_rules",
        "seed_srd_features",
        _d("2026-12-26"),
        "Resistance, speed and skill effects on SRD rows whose text states them",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_jack_of_all_trades",
        "seed_srd_features",
        _d("2026-12-27"),
        "Jack of All Trades skill bonus on the SRD Bard (both editions)",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_draconic_resistance",
        "seed_srd_features",
        _d("2026-12-27"),
        "Damage resistance on the SRD Draconic Ancestry options in both editions",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_restore_costs",
        "seed_srd_features",
        _d("2026-12-29"),
        "Restore costs on four 2024 SRD subclass features, and Elemental Affinity resistance",
        "seed_srd_features --club {slug} --apply",
    ),
    Entry(
        "srd_option_marks",
        "seed_srd_features",
        _d("2026-12-29"),
        "SRD marks on built-in feature options in both editions",
        "seed_srd_features --club {slug} --apply",
    ),
)

KEYS = tuple(e.key for e in ENTRIES)
assert len(set(KEYS)) == len(KEYS), "duplicate catch-up key"


def entry_for_key(key):
    for entry in ENTRIES:
        if entry.key == key:
            return entry
    return None


def run_command(entry, club):
    """The exact command line to run for this entry and club."""
    return "manage.py " + entry.run.format(slug=club.slug)


def _record(club, entries, source):
    keys = []
    for entry in entries:
        ClubCatchUp.objects.update_or_create(
            club=club,
            key=entry.key,
            defaults={
                "recorded_at": timezone.now(),
                "source": source,
                "app_version": settings.APP_VERSION or "",
            },
        )
        keys.append(entry.key)
    return keys


def record_catch_up(club, command_name, *, source="command"):
    """Record every entry for ``command_name``. Safe to call twice."""
    entries = [e for e in ENTRIES if e.command == command_name]
    if not entries:
        raise ValueError(f"No catch-up entry for command {command_name!r}")
    return _record(club, entries, source)


def record_key(club, key, *, source="manual"):
    entry = entry_for_key(key)
    if entry is None:
        raise ValueError(f"Unknown catch-up key {key!r}")
    return _record(club, [entry], source)


def missing_for(club, recorded_keys=None):
    """The entries this club still needs, in table order."""
    if recorded_keys is None:
        recorded_keys = set(club.catch_ups.values_list("key", flat=True))
    created = club.created.astimezone(datetime.UTC).date()
    return [
        e
        for e in ENTRIES
        if created < e.from_date and e.key not in recorded_keys and not (e.done and e.done(club))
    ]

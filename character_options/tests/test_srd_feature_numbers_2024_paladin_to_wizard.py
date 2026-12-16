"""Feature numbers on the SRD 5.2.1 Paladin to Wizard classes and the species."""

import importlib

import pytest

from character_options.feature_numbers import level_row
from character_options.tests.test_srd_shape import srd_module_errors

MODULES = (
    "character_options.srd.classes_paladin_ranger_rogue",
    "character_options.srd.classes_sorcerer_warlock_wizard",
    "character_options.srd.species_backgrounds_feats",
)

FILLED = {
    ("Paladin", "Lay On Hands"),
    ("Paladin", "Spellcasting"),
    ("Paladin", "Paladin's Smite"),
    ("Paladin", "Channel Divinity"),
    ("Paladin", "Faithful Steed"),
    ("Paladin/Oath of Devotion", "Holy Nimbus"),
    ("Ranger", "Spellcasting"),
    ("Ranger", "Favored Enemy"),
    ("Ranger", "Tireless"),
    ("Ranger", "Nature's Veil"),
    ("Rogue", "Sneak Attack"),
    ("Rogue", "Stroke of Luck"),
    ("Sorcerer", "Spellcasting"),
    ("Sorcerer", "Innate Sorcery"),
    ("Sorcerer", "Font of Magic"),
    ("Sorcerer", "Sorcerous Restoration"),
    ("Sorcerer/Draconic Sorcery", "Dragon Wings"),
    ("Sorcerer/Draconic Sorcery", "Dragon Companion"),
    ("Warlock", "Eldritch Invocations"),
    ("Warlock", "Pact Magic"),
    ("Warlock", "Magical Cunning"),
    ("Warlock", "Contact Patron"),
    ("Warlock", "Mystic Arcanum (level 6 spell)"),
    ("Warlock", "Mystic Arcanum (level 7 spell)"),
    ("Warlock", "Mystic Arcanum (level 8 spell)"),
    ("Warlock", "Mystic Arcanum (level 9 spell)"),
    ("Warlock/Fiend Patron", "Dark One's Own Luck"),
    ("Warlock/Fiend Patron", "Hurl Through Hell"),
    ("Wizard", "Spellcasting"),
    ("Wizard", "Arcane Recovery"),
    ("Wizard", "Signature Spells"),
    ("Dragonborn", "Breath Weapon"),
    ("Dragonborn", "Draconic Flight"),
    ("Dwarf", "Stonecunning"),
    ("Elf", "Elven Lineage"),
    ("Goliath", "Giant Ancestry"),
    ("Goliath", "Large Form"),
    ("Orc", "Adrenaline Rush"),
    ("Orc", "Relentless Endurance"),
    ("Tiefling", "Fiendish Legacy"),
}


def _owned_features():
    for name in MODULES:
        module = importlib.import_module(name)
        for cls in getattr(module, "CLASSES", ()):
            for feature in cls.features:
                yield cls.name, feature
            for sub in cls.subclasses:
                for feature in sub.features:
                    yield f"{cls.name}/{sub.name}", feature
        for species in getattr(module, "SPECIES", ()):
            for feature in species.features:
                yield species.name, feature


def _filled(feature):
    return bool(
        feature.uses_kind or feature.uses_count or feature.uses_ability or feature.recharge
    ) or bool(feature.level_table)


def _get(owner, name):
    return next(f for o, f in _owned_features() if o == owner and f.name == name)


@pytest.mark.story("U453")
@pytest.mark.parametrize("module_name", MODULES)
def test_modules_pass_the_field_checks(module_name):
    assert srd_module_errors(importlib.import_module(module_name)) == []


@pytest.mark.story("U453")
def test_exactly_the_planned_features_are_filled():
    filled = [(owner, f.name) for owner, f in _owned_features() if _filled(f)]
    assert len(filled) == len(set(filled))
    assert set(filled) == FILLED


@pytest.mark.story("U453")
def test_uses_and_recharge_by_value():
    innate = _get("Sorcerer", "Innate Sorcery")
    assert (innate.uses_kind, innate.uses_count, innate.recharge) == ("fixed", 2, "long")
    assert _get("Rogue", "Stroke of Luck").recharge == "short_or_long"
    luck = _get("Warlock/Fiend Patron", "Dark One's Own Luck")
    assert (luck.uses_kind, luck.uses_ability, luck.recharge) == ("ability", "charisma", "long")
    breath = _get("Dragonborn", "Breath Weapon")
    assert (breath.uses_kind, breath.recharge) == ("proficiency", "long")
    rush = _get("Orc", "Adrenaline Rush")
    assert (rush.uses_kind, rush.recharge) == ("proficiency", "short_or_long")
    signature = _get("Wizard", "Signature Spells")
    assert (signature.uses_kind, signature.uses_count, signature.recharge) == (
        "",
        0,
        "short_or_long",
    )


@pytest.mark.story("U453")
def test_tables_by_value():
    breath = _get("Dragonborn", "Breath Weapon").level_table
    assert level_row(breath, 5)["values"] == ["2d10"]
    assert level_row(breath, 10)["values"] == ["2d10"]
    sneak = _get("Rogue", "Sneak Attack").level_table
    assert level_row(sneak, 20)["values"] == ["10d6"]
    assert level_row(sneak, 4)["values"] == ["2d6"]
    font = _get("Sorcerer", "Font of Magic").level_table
    assert level_row(font, 1) is None
    assert level_row(font, 20)["values"] == ["20"]
    assert level_row(_get("Paladin", "Channel Divinity").level_table, 11)["values"] == ["3"]
    pact = _get("Warlock", "Pact Magic").level_table
    assert level_row(pact, 10)["values"] == ["4", "10"]
    wizard = _get("Wizard", "Spellcasting").level_table
    assert level_row(wizard, 20)["values"] == ["5", "25"]


@pytest.mark.story("U453")
def test_tables_start_at_or_above_the_feature_level():
    for owner, feature in _owned_features():
        table = feature.level_table
        if table:
            assert table["rows"][0]["level"] >= feature.level, (owner, feature.name)


@pytest.mark.story("U453")
def test_spellcasting_tables_have_no_slot_columns():
    for owner, feature in _owned_features():
        if feature.name in ("Spellcasting", "Pact Magic") and feature.level_table:
            columns = feature.level_table["columns"]
            assert set(columns) <= {"Cantrips", "Prepared Spells"}, (owner, columns)

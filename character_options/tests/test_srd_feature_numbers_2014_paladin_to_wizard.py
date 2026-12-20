"""Number fields on the 2014 (SRD 5.1) features of Paladin to Wizard and races."""

import pytest

from character_options.feature_numbers import level_row
from character_options.srd import (
    edition2014_classes_paladin_ranger_rogue as prr,
)
from character_options.srd import (
    edition2014_classes_sorcerer_warlock_wizard as swz,
)
from character_options.srd import (
    edition2014_species_backgrounds_feats as species,
)
from character_options.tests.test_srd_shape import srd_module_errors

pytestmark = pytest.mark.story("U453")

NUMBER_FIELDS = ("uses_kind", "uses_count", "uses_ability", "recharge", "level_table")


def _all_features(module):
    for cls in getattr(module, "CLASSES", ()):
        yield from cls.features
        for sub in cls.subclasses:
            yield from sub.features
    for sp in getattr(module, "SPECIES", ()):
        yield from sp.features


def _by_name(module):
    return {f.name: f for f in _all_features(module)}


def _filled(module):
    return {f.name for f in _all_features(module) if any(getattr(f, n) for n in NUMBER_FIELDS)}


@pytest.mark.parametrize("module", [prr, swz, species])
def test_modules_pass_shape(module):
    assert srd_module_errors(module) == []


def test_filled_feature_names():
    assert _filled(prr) == {
        "Divine Sense",
        "Lay on Hands",
        "Aura of Protection",
        "Aura of Courage",
        "Cleansing Touch",
        "Channel Divinity",
        "Aura of Devotion",
        "Holy Nimbus",
        "Spellcasting",
        "Sneak Attack",
        "Stroke of Luck",
    }
    assert _filled(swz) == {
        "Spellcasting",
        "Font of Magic",
        "Pact Magic",
        "Eldritch Invocations",
        "Mystic Arcanum (level 6 spell)",
        "Mystic Arcanum (level 7 spell)",
        "Mystic Arcanum (level 8 spell)",
        "Mystic Arcanum (level 9 spell)",
        "Eldritch Master",
        "Dark One's Own Luck",
        "Hurl Through Hell",
        "Signature Spells",
        "Overchannel",
    }
    assert _filled(species) == {"Breath Weapon", "Relentless Endurance", "Infernal Legacy"}


def test_paladin_values():
    f = _by_name(prr)
    touch = f["Cleansing Touch"]
    assert (touch.uses_kind, touch.uses_ability, touch.recharge) == ("ability", "charisma", "long")
    nimbus = f["Holy Nimbus"]
    assert (nimbus.uses_kind, nimbus.uses_count, nimbus.recharge) == ("fixed", 1, "long")
    assert f["Channel Divinity"].recharge == "short_or_long"
    aura = f["Aura of Protection"].level_table
    assert level_row(aura, 6)["values"] == ["10 feet"]
    assert level_row(aura, 18)["values"] == ["30 feet"]


def test_rogue_and_ranger_tables():
    f = _by_name(prr)
    assert level_row(f["Sneak Attack"].level_table, 20)["values"] == ["10d6"]
    assert level_row(f["Sneak Attack"].level_table, 4)["values"] == ["2d6"]
    assert f["Stroke of Luck"].recharge == "short_or_long"


def test_caster_tables():
    f = _by_name(swz)
    assert level_row(f["Font of Magic"].level_table, 20)["values"] == ["20"]
    assert f["Font of Magic"].recharge == "long"
    assert f["Font of Magic"].uses_kind == "table"
    pact = f["Pact Magic"].level_table
    assert pact["columns"] == ["Cantrips", "Spells Known"]
    assert level_row(pact, 11)["values"] == ["4", "11"]
    assert level_row(f["Eldritch Invocations"].level_table, 18)["values"] == ["8"]
    arcanum = f["Mystic Arcanum (level 9 spell)"]
    assert (arcanum.uses_kind, arcanum.uses_count, arcanum.recharge) == ("fixed", 1, "long")


def test_race_values():
    f = _by_name(species)
    breath = f["Breath Weapon"]
    assert (breath.uses_kind, breath.uses_count, breath.recharge) == ("fixed", 1, "short_or_long")
    assert level_row(breath.level_table, 11)["values"] == ["4d6"]
    assert f["Relentless Endurance"].recharge == "long"

"""Tests for the SRD 5.2.1 spell data file."""

import pytest

from items.spell_scrolls import SPELLS, SRD_ATTRIBUTION
from spells.models import Spell
from spells.srd import load_srd_data, load_srd_spells

pytestmark = pytest.mark.story("U750")

CLASS_NAMES = {"Bard", "Cleric", "Druid", "Paladin", "Ranger", "Sorcerer", "Warlock", "Wizard"}


def _by_name():
    return {spell["name"]: spell for spell in load_srd_spells()}


def test_names_levels_and_schools_equal_the_scroll_list():
    spells = load_srd_spells()
    assert len(spells) == 339
    assert {(s["name"], s["level"], s["school"]) for s in spells} == set(SPELLS)


def test_credit_is_the_srd_statement():
    data = load_srd_data()
    assert data["attribution"] == SRD_ATTRIBUTION
    assert data["source"] == "SRD 5.2.1"


def test_every_entry_is_a_valid_spell_with_srd_classes():
    for item in load_srd_spells():
        fields = {k: v for k, v in item.items() if k != "classes"}
        Spell(edition="2024", is_srd=True, **fields).full_clean(
            exclude=["club"], validate_unique=False, validate_constraints=False
        )
        assert item["classes"], item["name"]
        assert set(item["classes"]) <= CLASS_NAMES, item["name"]
        assert item["description"], item["name"]
        assert item["casting_time"] and item["range"] and item["duration"], item["name"]


def test_text_has_no_page_furniture_or_curly_names():
    for item in load_srd_spells():
        assert "’" not in item["name"]
        for key in ("description", "scaling_text", "material"):
            assert "System Reference Document" not in item[key], item["name"]
            assert "  " not in item[key], item["name"]
        assert not item["scaling_text"].startswith(("Using a", "Cantrip Upgrade"))


def test_fire_bolt_matches_the_pdf():
    spell = _by_name()["Fire Bolt"]
    assert spell == {
        "name": "Fire Bolt",
        "level": 0,
        "school": "evocation",
        "casting_time": "Action",
        "range": "120 feet",
        "verbal": True,
        "somatic": True,
        "material": "",
        "duration": "Instantaneous",
        "concentration": False,
        "ritual": False,
        "attack": "ranged",
        "save_ability": "",
        "damage_dice": "1d10",
        "damage_type": "fire",
        "description": (
            "You hurl a mote of fire at a creature or an object within range. Make a ranged "
            "spell attack against the target. On a hit, the target takes 1d10 Fire damage. "
            "A flammable object hit by this spell starts burning if it isn’t being worn or "
            "carried."
        ),
        "scaling_by": "character_level",
        "scaling_table": {
            "columns": ["Damage"],
            "rows": [
                {"level": 5, "values": ["2d10"]},
                {"level": 11, "values": ["3d10"]},
                {"level": 17, "values": ["4d10"]},
            ],
        },
        "scaling_text": (
            "The damage increases by 1d10 when you reach levels 5 (2d10), 11 (3d10), and 17 (4d10)."
        ),
        "classes": ["Sorcerer", "Wizard"],
    }


def test_fireball_matches_the_pdf():
    spell = _by_name()["Fireball"]
    assert spell["description"] == (
        "A bright streak flashes from you to a point you choose within range and then "
        "blossoms with a low roar into a fiery explosion. Each creature in a 20-foot-radius "
        "Sphere centered on that point makes a Dexterity saving throw, taking 8d6 Fire damage "
        "on a failed save or half as much damage on a successful one.\n\n"
        "Flammable objects in the area that aren’t being worn or carried start burning."
    )
    assert spell["scaling_text"] == "The damage increases by 1d6 for each spell slot level above 3."
    assert (spell["level"], spell["school"], spell["range"]) == (3, "evocation", "150 feet")
    assert spell["material"] == "a ball of bat guano and sulfur"
    assert (spell["verbal"], spell["somatic"], spell["concentration"]) == (True, True, False)
    assert (spell["save_ability"], spell["attack"]) == ("dexterity", "")
    assert (spell["damage_dice"], spell["damage_type"]) == ("8d6", "fire")
    assert spell["scaling_by"] == "slot_level"
    assert spell["scaling_table"] == {
        "columns": ["Damage"],
        "rows": [{"level": n, "values": [f"{n + 5}d6"]} for n in range(4, 10)],
    }
    assert spell["classes"] == ["Sorcerer", "Wizard"]


def test_cure_wounds_matches_the_pdf():
    spell = _by_name()["Cure Wounds"]
    assert spell["description"] == (
        "A creature you touch regains a number of Hit Points equal to 2d8 plus your "
        "spellcasting ability modifier."
    )
    assert (
        spell["scaling_text"] == "The healing increases by 2d8 for each spell slot level above 1."
    )
    assert (spell["level"], spell["school"], spell["casting_time"]) == (1, "abjuration", "Action")
    assert (spell["range"], spell["duration"], spell["material"]) == ("Touch", "Instantaneous", "")
    assert (spell["verbal"], spell["somatic"]) == (True, True)
    assert (spell["damage_dice"], spell["damage_type"], spell["scaling_table"]) == ("", "", {})
    assert spell["classes"] == ["Bard", "Cleric", "Druid", "Paladin", "Ranger"]


def test_wish_matches_the_pdf():
    spell = _by_name()["Wish"]
    assert (spell["level"], spell["school"], spell["casting_time"]) == (9, "conjuration", "Action")
    assert (spell["range"], spell["duration"]) == ("Self", "Instantaneous")
    assert (spell["verbal"], spell["somatic"], spell["material"]) == (True, False, "")
    assert (spell["damage_dice"], spell["damage_type"], spell["attack"]) == ("", "", "")
    assert spell["classes"] == ["Sorcerer", "Wizard"]
    text = spell["description"]
    assert text.startswith(
        "Wish is the mightiest spell a mortal can cast. By simply speaking aloud, you can "
        "alter reality itself."
    )
    assert text.endswith(
        "Finally, there is a 33 percent chance that you are unable to cast Wish ever again if "
        "you suffer this stress."
    )
    assert len(text) < 6000


def test_ritual_concentration_and_stat_blocks():
    spells = _by_name()
    assert spells["Alarm"]["ritual"] and spells["Alarm"]["casting_time"] == "1 minute"
    assert not spells["Fireball"]["ritual"]
    assert spells["Alter Self"]["concentration"]
    assert spells["Alter Self"]["duration"] == "Concentration, up to 1 hour"
    assert spells["Aid"]["classes"] == ["Bard", "Cleric", "Druid", "Paladin", "Ranger"]
    assert spells["Acid Splash"]["name"] == "Acid Splash"
    assert spells["Hunter's Mark"]["level"] == 1
    steed = spells["Find Steed"]["description"]
    assert "Otherworldly Steed" in steed and "Fey Step" in steed
    assert "Otherworldly Steed" not in spells["Fireball"]["description"]
    assert "Animated Object\nHuge or Smaller Construct" in spells["Animate Objects"]["description"]
    assert spells["Animate Objects"]["scaling_text"].endswith("spell slot level above 5.")
    assert "Prismatic Layers" in spells["Prismatic Wall"]["description"]
    assert "10d10" in spells["Symbol"]["description"]
    assert spells["Glyph of Warding"]["material"] == (
        "powdered diamond worth 200+ GP, which the spell consumes"
    )

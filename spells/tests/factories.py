"""Plain helpers that make spell records and casters. Not pytest fixtures."""

from character_options.effects import normalize
from character_options.models import CharacterClass, OptionFeature
from player_characters.models import Character, CharacterAddedClass
from spells.models import Spell

# Wizard table of the SRD 5.2.1: level, cantrips, prepared spells.
_WIZARD_ROWS = [(1, 3, 4), (2, 3, 5), (3, 3, 6), (4, 4, 7), (5, 4, 9), (6, 4, 10)]
_WIZARD_ROWS += [(7, 4, 11), (8, 4, 12), (9, 4, 14), (10, 5, 15)]
_PALADIN_ROWS = [(1, 3), (2, 4), (3, 5), (4, 6), (5, 6), (6, 7)]


def _spellcasting(club, cls, ability, amount, table, level=1, edition="", **kw):
    return OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Spellcasting",
        level=level,
        edition=edition,
        level_table=table,
        effects=normalize([{"target": "spellcasting", "key": ability, "amount": amount}]),
        **kw,
    )


def _class(club, name, edition):
    return CharacterClass.objects.create(club=club, name=name, edition=edition, hit_die=8)


def wizard_class(club, edition="2024"):
    """A Wizard with a Spellcasting feature: Intelligence, full caster, the SRD level table."""
    wizard = _class(club, "Wizard", edition)
    table = {
        "columns": ["Cantrips", "Prepared Spells"],
        "rows": [{"level": n, "values": [str(c), str(p)]} for n, c, p in _WIZARD_ROWS],
    }
    _spellcasting(club, wizard, "intelligence", "full_caster", table, edition=edition)
    return wizard


def paladin_class(club, edition="2024"):
    """A Paladin: Charisma, half caster, a Prepared Spells column. 2014 starts at level 2."""
    paladin = _class(club, "Paladin", edition)
    table = {
        "columns": ["Prepared Spells"],
        "rows": [{"level": n, "values": [str(p)]} for n, p in _PALADIN_ROWS],
    }
    level = 2 if edition == "2014" else 1
    _spellcasting(club, paladin, "charisma", "half_caster", table, level=level, edition=edition)
    return paladin


def warlock_class(club, edition="2024"):
    """A Warlock with Pact Magic: Charisma, pact slots."""
    warlock = _class(club, "Warlock", edition)
    table = {
        "columns": ["Cantrips", "Prepared Spells"],
        "rows": [{"level": 1, "values": ["2", "2"]}, {"level": 3, "values": ["2", "4"]}],
    }
    _spellcasting(club, warlock, "charisma", "pact_magic", table, edition=edition)
    return warlock


def fire_bolt(club, **kw):
    """Fire Bolt: a ranged spell attack, 1d10 fire, scaling by character level."""
    kw.setdefault("edition", "2024")
    return Spell.objects.create(
        club=club,
        name="Fire Bolt",
        level=0,
        school="evocation",
        casting_time="Action",
        range="120 feet",
        verbal=True,
        somatic=True,
        duration="Instantaneous",
        attack="ranged",
        damage_dice="1d10",
        damage_type="fire",
        scaling_by="character_level",
        scaling_table={
            "columns": ["Damage"],
            "rows": [{"level": 5, "values": ["2d10"]}, {"level": 11, "values": ["3d10"]}],
        },
        **kw,
    )


def fireball(club, **kw):
    """Fireball: a Dexterity save, 8d6 fire, scaling by slot level."""
    kw.setdefault("edition", "2024")
    return Spell.objects.create(
        club=club,
        name="Fireball",
        level=3,
        school="evocation",
        casting_time="Action",
        range="150 feet",
        verbal=True,
        somatic=True,
        material="a ball of bat guano and sulfur",
        duration="Instantaneous",
        save_ability="dexterity",
        damage_dice="8d6",
        damage_type="fire",
        scaling_by="slot_level",
        scaling_text="The damage increases by 1d6 for each slot level above 3.",
        **kw,
    )


def caster(club, owner, levels, **scores):
    """A character with the listed ``(class, level)`` pairs. The first is the main class."""
    first, first_level = levels[0]
    character = Character.objects.create(
        club=club,
        owner=owner,
        name="Caster",
        char_class=first.name,
        class_option=first,
        level=sum(n for _cls, n in levels),
        rules_edition=first.edition or "2024",
        **scores,
    )
    for position, (cls, n) in enumerate(levels[1:], start=1):
        CharacterAddedClass.objects.create(
            character=character, character_class=cls, levels=n, position=position
        )
    return character

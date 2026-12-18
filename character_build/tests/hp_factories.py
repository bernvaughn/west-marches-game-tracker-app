"""Plain helpers for hit point tests. Not pytest fixtures."""

from accounts.models import Membership
from character_build.models import HitPointLevel
from character_options.models import CharacterClass
from player_characters.models import Character, CharacterAddedClass

DICE = {"Barbarian": 12, "Fighter": 10, "Wizard": 6, "Rogue": 8}


def hit_die_classes(club):
    """Create one class per hit die: d12, d10, d6 and d8. Return {name: class}."""
    return {
        name: CharacterClass.objects.create(club=club, name=name, hit_die=die)
        for name, die in DICE.items()
    }


def _fighter(club):
    return CharacterClass.objects.get_or_create(
        club=club, name="Fighter", defaults={"hit_die": 10}
    )[0]


def _make(club, owner, name, level, max_hp, option):
    return Character.objects.create(
        club=club,
        owner=owner,
        name=name,
        char_class=option.name,
        class_option=option,
        level=level,
        max_hp=max_hp,
    )


def hand_fighter(club, owner, level=3, max_hp=28):
    """A fighter with a hand-entered max HP and no rows."""
    return _make(club, owner, "Hand Fighter", level, max_hp, _fighter(club))


def new_fighter(club, owner, level=5):
    """A fighter with no max HP and no rows."""
    return _make(club, owner, "New Fighter", level, None, _fighter(club))


def fighter_wizard(club, owner):
    """A Fighter 3 / Wizard 2, with no max HP and no rows."""
    character = _make(club, owner, "Fighter Wizard", 5, None, _fighter(club))
    wizard = CharacterClass.objects.get_or_create(
        club=club, name="Wizard", defaults={"hit_die": 6}
    )[0]
    CharacterAddedClass.objects.create(
        character=character, character_class=wizard, levels=2, position=1
    )
    return character


def hp_row(character, character_class, class_level, method, value=None, by=None):
    """Create a hit point row."""
    return HitPointLevel.objects.create(
        character=character,
        character_class=character_class,
        class_level=class_level,
        method=method,
        die=character_class.hit_die,
        value=value,
        by=by,
    )


def member_of(character):
    return Membership.objects.get(pk=character.owner_id)

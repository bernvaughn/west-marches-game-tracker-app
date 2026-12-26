"""Which armor and shields a character is not trained in.

Training is known only when the starting class has weapon training and the club has run the
armor training catch-up. Otherwise nothing is marked.
"""

from character_options.editions import club_edition
from character_options.models import OptionFeature
from items import armor

from . import build as build_module
from . import numbers


def _club_has_rows(club):
    effects = OptionFeature.objects.filter(club=club).values_list("effects", flat=True)
    return any(
        isinstance(effect, dict) and effect.get("target") == "armor_training"
        for row in effects
        if isinstance(row, list)
        for effect in row
    )


def training_keys(character, state):
    """Return the armor training keys of the build, or None when training is unknown."""
    class_id = character.class_option_id
    if class_id is None:
        return None
    weapon = [source for source, _e, _key in numbers.target_effects(state, "weapon_training")]
    if not any(source.class_id == class_id for source in weapon):
        return None
    if not _club_has_rows(character.club):
        return None
    return {
        key
        for _source, _effect, key in numbers.target_effects(state, "armor_training")
        if key is not None
    }


def untrained_ids(character, items, *, build=None):
    """Return the ids of armor and shield items the character is not trained in."""
    candidates = [(item, armor.category(item)) for item in items]
    candidates = [(item, cat) for item, cat in candidates if cat]
    if not candidates:
        return set()
    state = build if build is not None else build_module.load_build(character)
    keys = training_keys(character, state)
    if keys is None:
        return set()
    return {item.pk for item, cat in candidates if cat not in keys}


_NOT_CHANGED = "The sheet numbers do not change."
_SHIELD_2024 = (
    "You are not trained with shields. At the table you get no AC from this shield. "
    "The sheet still adds it."
)
_ARMOR_2024 = (
    "You are not trained in this armor. While you wear it, you have Disadvantage on D20 Tests "
    f"that use Strength or Dexterity, and you cannot cast spells. {_NOT_CHANGED}"
)
_ARMOR_2014 = (
    "You are not trained in this armor. While you wear it, you have disadvantage on ability "
    "checks, saving throws and attack rolls that use Strength or Dexterity, and you cannot "
    f"cast spells. {_NOT_CHANGED}"
)


def untrained_note(category, edition):
    """Return one plain sentence on what untrained armor means at the table."""
    if edition == "2024":
        return _SHIELD_2024 if category == "shield" else _ARMOR_2024
    return _ARMOR_2014


def character_edition(character):
    """Return the rules edition of the character."""
    return character.rules_edition or club_edition(character.club)

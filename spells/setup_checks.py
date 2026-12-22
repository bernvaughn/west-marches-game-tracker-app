"""Read-only checks of a club's casting setup. They return text and never write."""

from character_options.editions import edition_q
from character_options.models import CharacterClass, OptionFeature
from spells import casting
from spells.models import Spell


def is_casting(feature):
    """True when a feature has a spellcasting effect."""
    return any(
        isinstance(e, dict) and e.get("target") == "spellcasting" for e in feature.effects or []
    )


def column_warnings(feature):
    """Return one message for each level table column that looks like a count and is not read."""
    if not is_casting(feature):
        return []
    return [
        f'The level table of {feature} has a column "{name}" that the app does not read. '
        f"The app reads only {casting.READ_COLUMNS_TEXT}. "
        "Rename the column so characters get their counts."
        for name in casting.unread_count_columns(feature.level_table)
    ]


def subclass_warning(subclass):
    """Return a warning when a casting subclass can offer no spells, else an empty string."""
    if subclass.spell_list_class_id is not None:
        return ""
    features = OptionFeature.objects.filter(subclass=subclass, is_active=True)
    if not any(is_casting(f) for f in features):
        return ""
    if Spell.objects.filter(
        club_id=subclass.club_id, is_active=True, classes=subclass.character_class_id
    ).exists():
        return ""
    name = subclass.character_class.name
    return (
        f"{subclass} casts spells, but it has no spell list and the club has no {name} spells. "
        "Players cannot choose any spells. "
        "Edit the subclass and set its spell list, for example Wizard."
    )


def empty_reason(character, source):
    """Return why a source has no spells to offer."""
    if source.list_class_id is not None:
        has_spells = Spell.objects.filter(
            club_id=character.club_id, is_active=True, classes=source.list_class_id
        ).filter(edition_q(casting.edition_of(character)))
        if not has_spells.exists():
            name = CharacterClass.objects.get(pk=source.list_class_id).name
            return (
                "There are no spells to choose. "
                f"The club's spell list has no {name} spells. "
                f"Ask a club admin to set your subclass's spell list or add {name} spells."
            )
    return (
        "There are no spells to choose. "
        "The club's spell list has no spells for your class at your level. "
        "Ask a club admin to check the spell list."
    )

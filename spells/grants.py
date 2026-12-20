"""Spell grants from the subclass features active on a character."""

from dataclasses import dataclass

from character_build.build import load_build
from character_options.editions import edition_q
from character_options.models import OptionFeature, Subclass
from core import request_memo

from .casting import edition_of
from .models import FeatureSpell, Spell


@dataclass(frozen=True)
class Grant:
    source_key: str
    spell: Spell
    feature: OptionFeature
    subclass: Subclass
    always_prepared: bool


def for_character(character, *, build=None):
    """Return the active grants, one per spell and casting source."""
    if character.pk is None:
        return ()
    return request_memo.memo(
        ("spell_grants", character.pk),
        lambda: active_grants(character, build if build is not None else load_build(character)),
    )


def active_grants(character, build):
    """Read grants from a build, including a build for an unsaved character."""
    feature_ids = [feature.pk for feature in build.features if feature.subclass_id is not None]
    if not feature_ids:
        return ()
    levels = {entry.character_class.pk: entry.level for entry in build.levels}
    rows = (
        FeatureSpell.objects.filter(
            feature_id__in=feature_ids,
            option__isnull=True,
            spell__club_id=character.club_id,
            spell__is_active=True,
        )
        .filter(edition_q(edition_of(character), prefix="spell__"))
        .select_related("spell", "feature__subclass")
    )
    found = {}
    for row in rows:
        subclass = row.feature.subclass
        class_id = subclass.character_class_id
        if levels.get(class_id, 0) < row.level:
            continue
        source_key = f"class-{class_id}"
        key = (source_key, row.spell_id)
        previous = found.get(key)
        if previous is None or (row.always_prepared and not previous.always_prepared):
            found[key] = Grant(source_key, row.spell, row.feature, subclass, row.always_prepared)
    return tuple(found.values())

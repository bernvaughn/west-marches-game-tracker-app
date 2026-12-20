"""Spell grants from subclass and species features active on a character."""

from dataclasses import dataclass

from django.db.models import Q

from character_build.build import load_build
from character_options.editions import edition_q
from character_options.models import OptionFeature
from core import request_memo

from . import casting
from .models import FeatureSpell, Spell


@dataclass(frozen=True)
class Grant:
    source_key: str
    spell: Spell
    feature: OptionFeature
    from_name: str
    block_label: str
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
    features = {
        feature.pk: feature
        for feature in build.features
        if (feature.subclass_id is not None or feature.species_id is not None)
        and getattr(feature, "has_spell_grants", True)
    }
    if not features:
        return ()
    options = {
        slot.pick.option_id
        for slot in build.slots
        if slot.pick is not None and slot.pick.option_id is not None
    }
    levels = {entry.character_class.pk: entry for entry in build.levels}
    rows = (
        FeatureSpell.objects.filter(
            Q(option__isnull=True) | Q(option_id__in=options),
            feature_id__in=features,
            spell__club_id=character.club_id,
            spell__is_active=True,
        )
        .filter(edition_q(casting.edition_of(character), prefix="spell__"))
        .select_related("spell", "option")
    )
    species_sources = {}
    if any(feature.species_id is not None for feature in features.values()):
        for source in casting.sources(character, build=build):
            species_id = getattr(source.feature, "species_id", None)
            if species_id is not None:
                species_sources.setdefault(species_id, source.key)

    found = {}
    for row in rows:
        feature = features[row.feature_id]
        if feature.subclass_id is not None:
            subclass = feature.subclass
            class_id = subclass.character_class_id
            entry = levels.get(class_id)
            if entry is None or entry.level < row.level:
                continue
            source_key = f"class-{class_id}"
            from_name = subclass.name
            block_label = entry.character_class.name
        else:
            if build.total < row.level:
                continue
            species_id = feature.species_id
            source_key = species_sources.get(species_id, f"species-{species_id}")
            from_name = feature.name
            if row.option is not None:
                from_name = f"{from_name}: {row.option.name}"
            block_label = feature.species.name

        key = (source_key, row.spell_id)
        previous = found.get(key)
        if previous is None or (row.always_prepared and not previous.always_prepared):
            found[key] = Grant(
                source_key, row.spell, feature, from_name, block_label, row.always_prepared
            )
    return tuple(found.values())

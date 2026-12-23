"""Demo data for spells: Tilda has a full Cleric build, Aria has part of a Ranger build."""

from django.core.exceptions import ValidationError

from character_build.build import load_build
from player_characters.models import Character

from . import casting, pick_service, picks
from .models import CharacterSpellChange

DEMO_PICKS = {
    "Tilda Brightwater": {
        "cantrip": ["Guidance", "Light", "Sacred Flame"],
        "spell": ["Bless", "Cure Wounds", "Healing Word", "Shield of Faith"],
    },
    # Two of her six spells stay open, so her sheet still shows the choose prompt.
    "Aria Windrunner": {
        "spell": ["Cure Wounds", "Goodberry", "Hunter's Mark", "Pass without Trace"],
    },
}


def seed(club):
    """Choose the demo picks through the pick service. Safe to run again."""
    for name, wants in DEMO_PICKS.items():
        character = Character.objects.select_related("owner").filter(club=club, name=name).first()
        if character is None or character.owner is None:
            continue
        # Any spell history means a seed or a person chose or removed spells. Leave it alone.
        if CharacterSpellChange.objects.filter(character=character).exists():
            continue
        build = load_build(character)
        source = next(
            (
                s
                for s in casting.sources(character, build=build)
                if s.list_class_id == character.class_option_id
            ),
            None,
        )
        if source is None:
            continue
        new = []
        for list_name, names in wants.items():
            by_name = {
                s.name: s.pk for s in picks.available(character, source, list_name, build=build)
            }
            new += [(source.key, list_name, by_name[n]) for n in names if n in by_name]
        if new:
            try:
                pick_service.choose(character, new, by=character.owner)
            except ValidationError:
                continue

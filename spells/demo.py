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


def seed_swap_offer(club):
    """Tilda gains Cleric level 2, which opens one cantrip swap. Safe to run again."""
    from accounts.models import Membership
    from player_characters import classes
    from player_characters.models import CharacterLevelChange

    tilda = Character.objects.select_related("owner").filter(club=club, name="Tilda Brightwater")
    tilda = tilda.first()
    gm = Membership.objects.filter(club=club, user__email="gm@example.com").first()
    if tilda is None or gm is None or tilda.level != 1:
        return
    if CharacterLevelChange.objects.filter(character=tilda, kind="level_up").exists():
        return
    classes.level_up(tilda, to_level=2, classes=[None], by=gm)
    _fill_spell_slot(tilda)


def _fill_spell_slot(character):
    """Level 2 may open one more prepared spell. Pick it so the build stays full."""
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
        return
    _cantrips, limit = casting.counts(source)
    have = sum(
        1
        for p in picks.for_character(character)
        if p.source_key == source.key and p.list == "spell"
    )
    if limit is None or have >= limit:
        return
    by_name = {s.name: s.pk for s in picks.available(character, source, "spell", build=build)}
    if "Command" in by_name:
        try:
            pick_service.choose(
                character, [(source.key, "spell", by_name["Command"])], by=character.owner
            )
        except ValidationError:
            pass

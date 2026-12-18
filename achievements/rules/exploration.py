"""Exploration rules: map tiles and named places."""

from django.db.models import F, Min
from django.db.models.signals import m2m_changed

from map.models import FoundMark, LocationCredit, TileVisit

from . import Rule, club_today, register


def _tiles_earned_on(count):
    def earned_on(character):
        rows = list(
            TileVisit.objects.filter(character=character, map__club_id=character.club_id)
            .order_by(F("date").asc(nulls_last=True), "id")
            .values_list("date", flat=True)[count - 1 : count]
        )
        if not rows:
            return None
        return rows[0] or club_today(character.club)

    return earned_on


def _tiles_progress(count):
    def progress(character):
        have = TileVisit.objects.filter(character=character, map__club_id=character.club_id).count()
        return have, count

    return progress


def _discoverer_earned_on(character):
    marks = FoundMark.objects.filter(
        character=character, location__tile__map__club_id=character.club_id
    )
    credits = LocationCredit.objects.filter(
        characters=character, location__tile__map__club_id=character.club_id
    )
    if not (marks.exists() or credits.exists()):
        return None
    dates = [
        d
        for d in (marks.aggregate(d=Min("date"))["d"], credits.aggregate(d=Min("date"))["d"])
        if d is not None
    ]
    return min(dates) if dates else club_today(character.club)


def _credit_characters_changed(sender, instance, action, reverse, pk_set, **kwargs):
    if action != "post_add":
        return
    from achievements.signals import schedule
    from player_characters.models import Character

    if reverse:
        schedule(instance)
        return
    for character in Character.objects.filter(pk__in=pk_set or ()):
        schedule(character)


m2m_changed.connect(
    _credit_characters_changed,
    sender=LocationCredit.characters.through,
    dispatch_uid="achievements:map.LocationCredit.characters",
    weak=False,
)

for _count, _title in ((10, "Trailblazer"), (50, "Cartographer")):
    register(
        Rule(
            key=f"tiles_{_count}",
            title=_title,
            description=f"Explored {_count} map tiles",
            group="exploration",
            order=_count,
            earned_on=_tiles_earned_on(_count),
            progress=_tiles_progress(_count),
            triggers=(("map.TileVisit", "character"),),
        )
    )

register(
    Rule(
        key="discoverer",
        title="Discoverer",
        description="Found a named place",
        group="exploration",
        order=100,
        earned_on=_discoverer_earned_on,
        triggers=(("map.FoundMark", "character"),),
    )
)

"""A character's spell picks: read them, count them and say who may add or remove one."""

from django.db.models import Count, Q
from django.utils import timezone

from character_build import hit_points, undo
from character_options.editions import edition_q
from core import request_memo
from player_characters import life

from . import casting, grants
from .models import CharacterSpell, Spell


def for_character(character):
    """Return the character's picks with their spells. One query, memoised per request."""
    if character.pk is None:
        return ()
    return request_memo.memo(
        ("spell_picks", character.pk),
        lambda: tuple(CharacterSpell.objects.filter(character=character).select_related("spell")),
    )


def counts_for(characters):
    """Return ``{character_id: {(source_key, list): count}}`` in one query."""
    ids = [c.pk for c in characters]
    rows = (
        CharacterSpell.objects.filter(character_id__in=ids)
        .order_by()
        .values("character_id", "source_key", "list")
        .annotate(n=Count("id"))
    )
    found = {}
    for row in rows:
        found.setdefault(row["character_id"], {})[(row["source_key"], row["list"])] = row["n"]
    return found


def available(character, source, list, *, build=None):
    """Return the spells a source may pick for a list (``cantrip`` or ``spell``).

    Active spells of the character's edition. A spell with no classes goes to every source,
    and so does any spell when the source has no class (a feat or a species feature).
    Cantrips are level 0. Spells run from level 1 to the source's highest spell level.
    """
    spells = Spell.objects.filter(club_id=character.club_id, is_active=True).filter(
        edition_q(casting.edition_of(character))
    )
    if list == "cantrip":
        spells = spells.filter(level=0)
    else:
        spells = spells.filter(level__gte=1, level__lte=casting.max_spell_level(source))
    expanded = []
    always_prepared = []
    for grant in grants.for_character(character, build=build):
        if grant.source_key == source.key:
            (always_prepared if grant.always_prepared else expanded).append(grant.spell.pk)
    if source.list_class_id is not None:
        spells = spells.filter(
            Q(classes=source.list_class_id) | Q(classes__isnull=True) | Q(pk__in=expanded)
        )
    spells = spells.exclude(pk__in=always_prepared)
    return spells.distinct().order_by("level", "name")


def is_grant_only(source, granted):
    """True when a classless source grants spells and has no pick counts."""
    return (
        source.class_id is None
        and casting.counts(source) == (None, None)
        and any(grant.source_key == source.key for grant in granted)
    )


def can_add(membership, character, source, list, *, picks=None, build=None):
    """True when this member may add a pick for a source.

    The owner may while the character can act and the picks are below the count. A source
    with no count has no limit unless it is grant-only. A game master or club admin may at any time.
    """
    if membership is None or membership.club_id != character.club_id:
        return False
    if hit_points.can_correct(membership, character):
        return True
    if character.owner_id != membership.pk or not life.can_act(character):
        return False
    if source.class_id is None and is_grant_only(
        source, grants.for_character(character, build=build)
    ):
        return False
    cantrips, spells = casting.counts(source)
    limit = cantrips if list == "cantrip" else spells
    if limit is None:
        return True
    rows = for_character(character) if picks is None else picks
    return sum(1 for p in rows if p.source_key == source.key and p.list == list) < limit


def can_remove(membership, pick, *, now=None):
    """True when this member may take a pick back.

    The owner may for 24 hours, on a pick they made, while the character can act. A game
    master or club admin may at any time.
    """
    if membership is None or pick is None:
        return False
    character = pick.character
    if hit_points.can_correct(membership, character):
        return True
    if membership.club_id != character.club_id or character.owner_id != membership.pk:
        return False
    if pick.by_id != membership.pk or not life.can_act(character):
        return False
    return (now or timezone.now()) - pick.at < undo.UNDO_WINDOW

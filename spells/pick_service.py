"""Writers and readers of spell picks: choose, remove, preview, history and what is missing.

Every writer locks the character, reads the casting sources fresh and writes one
``CharacterSpellChange`` for each pick it adds or removes.
"""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from character_build import hit_points, numbers
from character_build.build import load_build
from character_options import rules
from player_characters.models import Character

from . import casting, grants, picks
from .models import CharacterSpell, CharacterSpellChange

Action = CharacterSpellChange.Action
LISTS = ("cantrip", "spell")
_TARGETS = {"cantrip": "cantrips_known", "spell": "spells_prepared"}

__all__ = ["choose", "history", "limits", "may_choose", "missing", "pending", "preview", "remove"]


def limits(character, *, build=None, worn=numbers._UNSET):
    """Return ``{(source_key, list): int or None}`` from the worked sheet numbers.

    Adjustment lines count. None means the class table has no column: no limit.
    """
    state = build if build is not None else load_build(character)
    worked = numbers.sheet_numbers(character, build=state, worn=worn)
    out = {}
    for source in casting.sources(character, build=state):
        for list_name, target in _TARGETS.items():
            number = worked.get((target, source.key))
            out[(source.key, list_name)] = None if number is None else number.total
    return out


def may_choose(membership, character):
    """True for the owner while the character can act, and for a GM or club admin."""
    return hit_points.can_choose(membership, character)


def _need_note(note):
    note = (note or "").strip()
    if not note:
        raise ValidationError("Write a note to say why you remove this spell.")
    if len(note) > rules.NOTE_MAX:
        raise ValidationError(f"Keep the note to {rules.NOTE_MAX} characters.")
    return note


def _check_picks(locked, by_key, found, new, *, build):
    """Return ``[(source, list, spell)]`` for the picks. Raise for a bad pick."""
    seen = set()
    out = []
    cache = {}
    for source_key, list_name, spell_id in new:
        source = by_key.get(source_key)
        if source is None:
            raise ValidationError("That spell source does not exist.")
        if list_name not in LISTS:
            raise ValidationError("A pick is a cantrip or a spell.")
        key = (source_key, list_name, int(spell_id))
        if key in seen:
            raise ValidationError("Each spell can be chosen once.")
        seen.add(key)
        if (source_key, int(spell_id)) in found:
            raise ValidationError("You already picked that spell for this source.")
        if (source_key, list_name) not in cache:
            cache[(source_key, list_name)] = {
                s.pk: s for s in picks.available(locked, source, list_name, build=build)
            }
        spell = cache[(source_key, list_name)].get(int(spell_id))
        if spell is None:
            raise ValidationError("That spell is not on the list for this source.")
        out.append((source, list_name, spell))
    return out


def _over_limit(by_key, limit, counts, chosen):
    """Return ``{(source_key, list): entry}`` for each list the picks push over its cap."""
    added = {}
    for source, list_name, _spell in chosen:
        key = (source.key, list_name)
        added[key] = added.get(key, 0) + 1
    out = {}
    for (source_key, list_name), n in added.items():
        cap = limit.get((source_key, list_name))
        have = counts.get((source_key, list_name), 0)
        if cap is None or have + n <= cap:
            continue
        word = "cantrips" if list_name == "cantrip" else "spells"
        base = f"{by_key[source_key].label} can have {cap} {word}."
        untick = min(n, have + n - cap)
        out[(source_key, list_name)] = {
            "base": base,
            "ticked": n,
            "untick": untick,
            "message": f"{base} You ticked {n}. Untick {untick}.",
        }
    return out


def choose(character, new, *, by):
    """Add picks. A pick is ``(source_key, list, spell_id)``. Return the new picks."""
    with transaction.atomic():
        locked = Character.objects.select_for_update().get(pk=character.pk)
        if not may_choose(by, locked):
            raise ValidationError("You cannot choose spells for this character.")
        if not new:
            raise ValidationError("Choose at least one spell.")
        state = load_build(locked)
        by_key = {s.key: s for s in casting.sources(locked, build=state)}
        existing = list(CharacterSpell.objects.filter(character=locked))
        found = {(p.source_key, p.spell_id) for p in existing}
        chosen = _check_picks(locked, by_key, found, new, build=state)
        limit = limits(locked, build=state)
        counts = {}
        for p in existing:
            counts[(p.source_key, p.list)] = counts.get((p.source_key, p.list), 0) + 1
        over = _over_limit(by_key, limit, counts, chosen)
        if over:
            raise ValidationError(f"{next(iter(over.values()))['base']} Choose fewer.")
        now = timezone.now()
        rows = []
        for source, list_name, spell in chosen:
            rows.append(
                CharacterSpell.objects.create(
                    character=locked,
                    spell=spell,
                    source_key=source.key,
                    list=list_name,
                    by=by,
                    at=now,
                )
            )
            CharacterSpellChange.objects.create(
                character=locked,
                spell=spell,
                spell_name=spell.name[:60],
                source_label=source.label[:60],
                action=Action.ADDED,
                by=by,
                at=now,
            )
        return rows


def remove(pick, *, by, note="", now=None):
    """Take a pick back. The owner needs no note; a GM or club admin does."""
    with transaction.atomic():
        locked = Character.objects.select_for_update().get(pk=pick.character_id)
        current = CharacterSpell.objects.select_related("spell", "character").filter(pk=pick.pk)
        current = current.first()
        if current is None:
            raise ValidationError("That spell was already removed.")
        if not picks.can_remove(by, current, now=now):
            raise ValidationError("You cannot remove this spell.")
        text = _need_note(note) if hit_points.can_correct(by, locked) else ""
        sources = {s.key: s.label for s in casting.sources(locked)}
        CharacterSpellChange.objects.create(
            character=locked,
            spell=current.spell,
            spell_name=current.spell.name[:60],
            source_label=sources.get(current.source_key, current.source_key)[:60],
            action=Action.REMOVED,
            note=text,
            by=by,
            at=now or timezone.now(),
        )
        current.delete()


def preview(character, new, *, build=None):
    """Return what the picks would change. Nothing is saved."""
    state = build if build is not None else load_build(character)
    by_key = {s.key: s for s in casting.sources(character, build=state)}
    worked = numbers.sheet_numbers(character, build=state)
    limit = limits(character, build=state)
    counts = picks.counts_for([character]).get(character.pk, {})
    chosen = _check_picks(
        character,
        by_key,
        {(p.source_key, p.spell_id) for p in picks.for_character(character)},
        new,
        build=state,
    )
    over = _over_limit(by_key, limit, counts, chosen)
    blocks = []
    for source in by_key.values():
        lists = []
        for list_name in LISTS:
            mine = [(s, sp) for s, lst, sp in chosen if s.key == source.key and lst == list_name]
            if not mine:
                continue
            before = counts.get((source.key, list_name), 0)
            lists.append(
                {
                    "list": list_name,
                    "title": "Cantrips" if list_name == "cantrip" else "Spells",
                    "before": before,
                    "after": before + len(mine),
                    "limit": limit.get((source.key, list_name)),
                    "over": over.get((source.key, list_name), {}).get("message", ""),
                    "spells": [
                        {"spell": sp, "own_number": casting.own_number(sp, source, worked)}
                        for _s, sp in mine
                    ],
                }
            )
        if lists:
            blocks.append({"label": source.label, "lists": lists})
    return blocks


def history(character):
    """Return every add and remove of the character, newest first."""
    return CharacterSpellChange.objects.filter(character=character).select_related("by__user")


def missing(character, counts, *, build):
    """Return the labels of the sources whose count is above the picks."""
    state = build
    limit = limits(character, build=state, worn=None)
    have = counts.get(character.pk, {})
    labels = []
    for source in casting.sources(character, build=state):
        for list_name in LISTS:
            cap = limit.get((source.key, list_name))
            if cap is not None and have.get((source.key, list_name), 0) < cap:
                labels.append(source.label)
                break
    return labels


_SLOT_PROGRESSIONS = ("full_caster", "half_caster", "third_caster", "pact_magic")


def pending(character, *, build):
    """Return the labels of the sources that still have spells to pick.

    A list is short when its limit is above the picks, or, for the spell list with no limit,
    when the source has slots and no spell pick. A short list counts only when the club has
    a spell the source can still pick. A grant-only source never counts.
    """
    state = build
    granted = grants.for_character(character, build=state)
    limit = limits(character, build=state, worn=None)
    mine = picks.for_character(character)
    labels = []
    for source in casting.sources(character, build=state):
        if picks.is_grant_only(source, granted):
            continue
        own = [p for p in mine if p.source_key == source.key]
        taken = {p.spell_id for p in own}
        for list_name in LISTS:
            have = sum(1 for p in own if p.list == list_name)
            cap = limit.get((source.key, list_name))
            if cap is not None:
                short = have < cap
            else:
                short = (
                    list_name == "spell" and source.progression in _SLOT_PROGRESSIONS and not have
                )
            if not short:
                continue
            found = picks.available(character, source, list_name, build=state)
            if found.exclude(pk__in=taken).exists():
                labels.append(source.label)
                break
    return labels

"""Spell swap offers: one swap a class earns for each class level gained."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from character_build import build as build_module
from character_options import rules, spell_slots
from player_characters.models import Character

from . import casting, pick_service, picks
from .models import CharacterSpell, CharacterSpellChange, SpellSwapOffer

CANTRIP, SPELL, ANY = "cantrip", "spell", "any"
MAGE_HAND = "mage hand"


def _has_spells_known(source):
    table = getattr(source.feature, "level_table", None) or {}
    return "spells known" in [str(c).strip().lower() for c in table.get("columns", [])]


def pools(source, subclass=None):
    """Return the pools a source gets for one class level. A feat or species source gets none."""
    if source.class_id is None:
        return []
    if source.edition == "2014":
        return [SPELL] if _has_spells_known(source) else []
    kind = source.progression
    name = source.label.lower()
    if kind == spell_slots.THIRD:
        return [ANY]
    if kind == "pact_magic":
        return [CANTRIP, SPELL]
    if kind == spell_slots.FULL:
        if name in ("cleric", "druid"):
            return [CANTRIP]
        if name == "wizard":
            return []
        return [CANTRIP, SPELL]
    return []


def locked_name(source, subclass):
    """Return the lower-case spell name that cannot be swapped out, or ''."""
    if subclass is not None and subclass.name.lower() == "arcane trickster":
        return MAGE_HAND
    return ""


def on_level_change(character, *, before, after, by, row):
    """Open swap offers for each class level gained by a level up."""
    if row is None or row.kind != "level_up":
        return
    gained = {
        pk: (before.get(pk, 0), level) for pk, level in after.items() if level > before.get(pk, 0)
    }
    if not gained:
        return
    state = build_module.load_build(character)
    picks = list(CharacterSpell.objects.filter(character=character).select_related("spell"))
    for source in casting.sources(character, build=state):
        if source.class_id not in gained:
            continue
        subclass = state.chosen_subclasses.get(source.class_id)
        lists = {p.list for p in picks if p.source_key == source.key}
        for pool in pools(source, subclass):
            if not lists & ({CANTRIP, SPELL} if pool == ANY else {pool}):
                continue
            low, high = gained[source.class_id]
            for level in range(low + 1, high + 1):
                SpellSwapOffer.objects.get_or_create(
                    character=character,
                    source_key=source.key,
                    class_level=level,
                    pool=pool,
                    defaults={"source_label": source.label[:60]},
                )


def open_offers(character):
    """Return the open offers of a character, lowest class level first."""
    found = SpellSwapOffer.objects.filter(character=character, state="open")
    return found.order_by("class_level", "created_at", "id")


def _lists(offer):
    return [CANTRIP, SPELL] if offer.pool == ANY else [offer.pool]


def _source(character, offer, state):
    for source in casting.sources(character, build=state):
        if source.key == offer.source_key:
            return source
    return None


def _locked(source, state):
    return locked_name(source, state.chosen_subclasses.get(source.class_id))


def options(character, offer, *, build=None):
    """Return ``(picks, spells)``: the picks that can go out, and the spells that can come in.

    ``spells`` maps a list name to the spells the source can still pick for that list.
    """
    state = build if build is not None else build_module.load_build(character)
    source = _source(character, offer, state)
    if source is None:
        return [], {}
    lists = _lists(offer)
    mine = list(
        CharacterSpell.objects.filter(
            character=character, source_key=offer.source_key, list__in=lists
        )
        .select_related("spell")
        .order_by("list", "spell__level", "spell__name")
    )
    locked = _locked(source, state)
    old = [p for p in mine if p.spell.name.lower() != locked or not locked]
    taken = {
        p.spell_id
        for p in CharacterSpell.objects.filter(character=character, source_key=source.key)
    }
    new = {
        name: [
            s for s in picks.available(character, source, name, build=state) if s.pk not in taken
        ]
        for name in lists
    }
    return old, new


def _note(text):
    return text[: rules.NOTE_MAX]


def swap(offer, pick, new_spell_id, *, by, now=None):
    """Swap one pick for another spell of the same list. Close the offer as used."""
    with transaction.atomic():
        locked_character = Character.objects.select_for_update().get(pk=offer.character_id)
        current = SpellSwapOffer.objects.select_for_update().get(pk=offer.pk)
        if current.state != "open":
            raise ValidationError("You already used the swap for this level.")
        if not pick_service.may_choose(by, locked_character):
            raise ValidationError("You cannot choose spells for this character.")
        old = (
            CharacterSpell.objects.select_related("spell")
            .filter(pk=pick.pk, character=locked_character)
            .first()
        )
        if old is None:
            raise ValidationError("That spell was already removed.")
        state = build_module.load_build(locked_character)
        source = _source(locked_character, current, state)
        if source is None:
            raise ValidationError("This class no longer casts spells.")
        if old.source_key != current.source_key or old.list not in _lists(current):
            raise ValidationError("That spell cannot be swapped for this level.")
        if _locked(source, state) and old.spell.name.lower() == _locked(source, state):
            raise ValidationError("Mage Hand cannot be swapped out.")
        found = {s.pk: s for s in picks.available(locked_character, source, old.list, build=state)}
        new = found.get(int(new_spell_id))
        if new is None:
            raise ValidationError("That spell is not on the list for this source.")
        if CharacterSpell.objects.filter(
            character=locked_character, source_key=source.key, spell=new
        ).exists():
            raise ValidationError("You already picked that spell for this source.")
        at = now or timezone.now()
        label = current.source_label
        old_name, new_name = old.spell.name[:60], new.name[:60]
        old.delete()
        row = CharacterSpell.objects.create(
            character=locked_character,
            spell=new,
            source_key=source.key,
            list=old.list,
            by=by,
            at=at,
        )
        where = f"{label} level {current.class_level}"
        Action = CharacterSpellChange.Action
        CharacterSpellChange.objects.create(
            character=locked_character,
            spell=old.spell,
            spell_name=old_name,
            source_label=label,
            action=Action.REMOVED,
            note=_note(f"Swapped for {new.name} at {where}"),
            by=by,
            at=at,
        )
        CharacterSpellChange.objects.create(
            character=locked_character,
            spell=new,
            spell_name=new_name,
            source_label=label,
            action=Action.ADDED,
            note=_note(f"Swapped in for {old.spell.name} at {where}"),
            by=by,
            at=at,
        )
        current.state = "used"
        current.closed_by = by
        current.closed_at = at
        current.removed_name = old_name
        current.added_name = new_name
        current.save(
            update_fields=["state", "closed_by", "closed_at", "removed_name", "added_name"]
        )
        return row


def skip(offer, *, by):
    """Close an open offer as skipped."""
    with transaction.atomic():
        locked_character = Character.objects.select_for_update().get(pk=offer.character_id)
        current = SpellSwapOffer.objects.select_for_update().get(pk=offer.pk)
        if current.state != "open":
            raise ValidationError("You already used the swap for this level.")
        if not pick_service.may_choose(by, locked_character):
            raise ValidationError("You cannot choose spells for this character.")
        current.state = "skipped"
        current.closed_by = by
        current.closed_at = timezone.now()
        current.save(update_fields=["state", "closed_by", "closed_at"])
        return current

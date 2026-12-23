"""Spell swap offers: one swap a class earns for each class level gained."""

from character_build import build as build_module
from character_options import spell_slots

from . import casting
from .models import CharacterSpell, SpellSwapOffer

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

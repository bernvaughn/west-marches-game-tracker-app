"""Spell numbers: attack, save DC, counts and slots, one set for each casting source."""

from character_build import numbers
from character_options import rules

from . import casting

_ABILITY_LABELS = {key: label for key, _short, label in rules.ABILITIES}


def _source(ctx, key):
    return next((s for s in casting.sources(ctx.character, build=ctx.state) if s.key == key), None)


def _ability_part(ctx, key):
    """Return (modifier, label of the ability) for a source, or (None, a generic name)."""
    source = _source(ctx, key)
    if source is None or source.ability is None:
        return None, "spellcasting ability"
    return ctx.modifiers.get(source.ability), _ABILITY_LABELS[source.ability]


def _attack(ctx, key):
    mod, ability = _ability_part(ctx, key)
    label = f"Proficiency bonus + {ability} modifier"
    return (None if mod is None else ctx.bonus + mod), label


def _dc(ctx, key):
    mod, ability = _ability_part(ctx, key)
    label = f"8 + Proficiency bonus + {ability} modifier"
    return (None if mod is None else 8 + ctx.bonus + mod), label


def _cantrips(ctx, key):
    source = _source(ctx, key)
    return (None if source is None else casting.counts(source)[0]), "Class table"


def _prepared(ctx, key):
    source = _source(ctx, key)
    return (None if source is None else casting.counts(source)[1]), "Class table"


def _slots(ctx, key):
    result = casting.slots(ctx.character, build=ctx.state)
    return result.levels[int(key) - 1], result.working or "Spell slots table"


def _pact(ctx, key):
    result = casting.slots(ctx.character, build=ctx.state)
    if result.pact is None:
        return None, "Pact Magic"
    count, level = result.pact
    return count, f"{result.pact_working}: slots of level {level}"


def _per_source(title):
    def keys(state):
        return [
            (s.key, f"{title} ({s.label})") for s in casting.sources(state.character, build=state)
        ]

    return keys


def _slot_keys(state):
    result = casting.slots(state.character, build=state)
    return [(str(n), f"Level {n} slots") for n, count in enumerate(result.levels, 1) if count]


def _pact_keys(state):
    result = casting.slots(state.character, build=state)
    return [("", "Pact slots")] if result.pact is not None else []


def register():
    """Register the spell numbers. Called from ``SpellsConfig.ready``."""
    for target, provider, title in (
        ("spell_attack", _attack, "Spell attack"),
        ("spell_dc", _dc, "Spell save DC"),
        ("cantrips_known", _cantrips, "Cantrips known"),
        ("spells_prepared", _prepared, "Spells prepared"),
    ):
        numbers.register_base(target, provider, kind=numbers.COMPUTED)
        numbers.register_keys(target, _per_source(title))
    numbers.register_base("spell_slots", _slots, kind=numbers.COMPUTED)
    numbers.register_keys("spell_slots", _slot_keys)
    numbers.register_base("pact_slots", _pact, kind=numbers.COMPUTED)
    numbers.register_keys("pact_slots", _pact_keys)

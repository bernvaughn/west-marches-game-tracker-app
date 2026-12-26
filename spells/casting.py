"""Casting sources and slots, read from a character's build.

A casting source is one class, feat or feature with a ``spellcasting`` effect. Nothing
here adds a query: it reads the build and the effects in it.
"""

from dataclasses import dataclass

from character_build import build as build_module
from character_build import numbers
from character_options import rules, spell_slots
from character_options.editions import DEFAULT_EDITION
from character_options.models import Feat
from core.formatting import DASH, format_modifier

_SLOT_KINDS = (spell_slots.FULL, spell_slots.HALF, spell_slots.THIRD)
_ABILITY_LABELS = {key: label for key, _short, label in rules.ABILITIES}
_KIND_TEXT = {
    spell_slots.FULL: "full caster",
    spell_slots.HALF: "half caster",
    spell_slots.THIRD: "third caster",
}
_CANTRIP_COLUMNS = ("cantrips", "cantrips known")
_SPELL_COLUMNS = ("prepared spells", "spells known")
READ_COLUMNS_TEXT = '"Cantrips", "Cantrips known", "Prepared spells" or "Spells known"'


@dataclass(frozen=True)
class CastingSource:
    """One way a character casts spells.

    ``ability`` is None until a player choice is made. ``progression`` is the effect
    amount: ``full_caster``, ``half_caster``, ``third_caster``, ``pact_magic`` or
    ``no_slots``. ``class_id`` is None for a feat or a species feature. ``feature`` holds
    the level table that gives the counts.
    """

    key: str
    label: str
    ability: object
    progression: str
    class_id: object
    class_level: int
    feature: object
    edition: str = DEFAULT_EDITION
    list_class_id: object = None


@dataclass(frozen=True)
class Slots:
    """The slots of a character. ``levels`` is the count of slots of level 1 to 9."""

    levels: tuple
    caster_level: int
    working: str
    pact: object = None
    pact_working: str = ""


def edition_of(character):
    """Return the rules edition of a character; blank means the default."""
    return getattr(character, "rules_edition", "") or DEFAULT_EDITION


def _class_level(state, class_id):
    if class_id is None:
        return state.total
    for entry in state.levels:
        if entry.character_class.pk == class_id:
            return entry.level
    return state.total


def _key_label(source):
    """Return the key and label of a source: a class, a feat or any other feature."""
    obj = source.obj
    if source.pick is None and source.class_id is not None:
        feature = source.feature
        cls = feature.character_class or feature.subclass.character_class
        return f"class-{source.class_id}", cls.name
    prefix = "feat" if isinstance(obj, Feat) else "feature"
    return f"{prefix}-{obj.pk}", obj.name


def sources(character, *, build=None):
    """Return the casting sources of a character. The first effect for a key wins."""
    state = build if build is not None else build_module.load_build(character)
    edition = edition_of(character)
    found = {}
    for source, effect, key in numbers.target_effects(state, "spellcasting"):
        source_key, label = _key_label(source)
        if source_key in found:
            continue
        feature = source.obj if hasattr(source.obj, "level_table") else source.feature
        list_class_id = source.class_id
        subclass = state.chosen_subclasses.get(source.class_id)
        if subclass is not None and subclass.spell_list_class_id:
            list_class_id = subclass.spell_list_class_id
        found[source_key] = CastingSource(
            source_key,
            label,
            key or None,
            effect["amount"],
            source.class_id,
            _class_level(state, source.class_id),
            feature,
            edition,
            list_class_id,
        )
    return list(found.values())


def unread_count_columns(level_table):
    """Return the column names that look like a spell count but that the app does not read."""
    found = []
    for column in (level_table or {}).get("columns", []):
        name = str(column).strip().lower()
        if name in _CANTRIP_COLUMNS + _SPELL_COLUMNS or "slot" in name:
            continue
        counts = (
            "cantrip" in name
            or "prepared" in name
            or name in ("known", "spells")
            or ("spell" in name and "known" in name)
        )
        if counts:
            found.append(str(column).strip())
    return found


def _cell(feature, class_level, names):
    table = getattr(feature, "level_table", None) or {}
    columns = [str(c).strip().lower() for c in table.get("columns", [])]
    index = next((columns.index(n) for n in names if n in columns), None)
    if index is None:
        return None
    row = None
    for candidate in table.get("rows", []):
        if candidate["level"] <= class_level:
            row = candidate
    if row is None:
        return None
    try:
        return int(row["values"][index].strip())
    except ValueError:
        return None


def counts(source):
    """Return ``(cantrips, spells)`` for a source. Each is an int, or None for no column."""
    return (
        _cell(source.feature, source.class_level, _CANTRIP_COLUMNS),
        _cell(source.feature, source.class_level, _SPELL_COLUMNS),
    )


def _slot_row(caster_level):
    if caster_level <= 0:
        return (0,) * 9
    return spell_slots.MULTICLASS_SLOTS[min(caster_level, 20)]


def slots(character, *, build=None):
    """Return the ``Slots`` of a character, with the working text."""
    edition = edition_of(character)
    casters = [s for s in sources(character, build=build) if s.progression in _SLOT_KINDS]
    if len(casters) == 1:
        one = casters[0]
        caster_level = spell_slots.single_class_caster_level(
            one.progression, one.class_level, edition
        )
        working = (
            f"{one.label} {one.class_level}, {_KIND_TEXT[one.progression]}: "
            f"caster level {caster_level}"
        )
    elif casters:
        pairs = [(s.progression, s.class_level) for s in casters]
        caster_level = spell_slots.multiclass_caster_level(pairs, edition)
        parts = ", ".join(
            f"{s.label} {s.class_level} ({_KIND_TEXT[s.progression]})" for s in casters
        )
        working = f"{parts}: caster level {caster_level}"
    else:
        caster_level, working = 0, ""
    pact, pact_working = None, ""
    pacts = [s for s in sources(character, build=build) if s.progression == "pact_magic"]
    if pacts:
        best = max(pacts, key=lambda s: s.class_level)
        entry = spell_slots.PACT_SLOTS.get(min(best.class_level, 20))
        if entry is not None:
            pact = entry
            pact_working = f"{best.label} {best.class_level}, Pact Magic"
    return Slots(_slot_row(caster_level), caster_level, working, pact, pact_working)


def max_spell_level(source, *, build=None):
    """Return the highest spell level a source can prepare or know: 0 for cantrips only.

    A class counts its own slots, not the character's. Pact Magic gives its slot level.
    A source with no slots can pick level 1 spells.
    """
    edition = edition_of(build.character) if build is not None else source.edition
    if source.progression == "pact_magic":
        entry = spell_slots.PACT_SLOTS.get(min(source.class_level, 20))
        return entry[1] if entry else 0
    if source.progression not in _SLOT_KINDS:
        return 1
    level = spell_slots.single_class_caster_level(source.progression, source.class_level, edition)
    row = _slot_row(level)
    return max((n for n, count in enumerate(row, start=1) if count), default=0)


def own_number(spell, source, sheet_numbers):
    """Return the character's own number for a spell, such as "+7 to hit".

    Give "DC 15 Dexterity save" for a saving throw. A total that is None shows a dash.
    A spell with neither an attack nor a save gives an empty string.
    """
    parts = []
    if spell.attack:
        number = sheet_numbers.get(("spell_attack", source.key))
        parts.append(f"{format_modifier(number.total if number else None)} to hit")
    if spell.save_ability:
        number = sheet_numbers.get(("spell_dc", source.key))
        total = DASH if number is None or number.total is None else number.total
        parts.append(f"DC {total} {_ABILITY_LABELS.get(spell.save_ability, '')} save")
    return ", ".join(parts)


def _damage_dice(spell, character_level):
    """Return the damage dice of a spell. A spell that scales by character level reads its table."""
    if spell.scaling_by == "character_level":
        table = spell.scaling_table or {}
        row = None
        for candidate in table.get("rows", []):
            if candidate["level"] <= character_level:
                row = candidate
        if row is not None and row.get("values"):
            return str(row["values"][0]).strip()
    return spell.damage_dice


def own_chips(spell, source, sheet_numbers, character_level):
    """Return short chips with the character's own numbers, such as "+7 to hit" or "DC 15 Dex".

    A damage chip such as "2d10 fire" follows. A ``source`` of None gives the damage chip only.
    """
    chips = []
    if source is not None and spell.attack:
        number = sheet_numbers.get(("spell_attack", source.key))
        chips.append(f"{format_modifier(number.total if number else None)} to hit")
    if source is not None and spell.save_ability:
        number = sheet_numbers.get(("spell_dc", source.key))
        total = DASH if number is None or number.total is None else number.total
        short = next((s for k, s, _l in rules.ABILITIES if k == spell.save_ability), "")
        chips.append(f"DC {total} {short.title()}")
    dice = _damage_dice(spell, character_level)
    if dice:
        kind = spell.get_damage_type_display().lower() if spell.damage_type else ""
        chips.append(f"{dice} {kind}".strip())
    return chips

"""The max HP base: the hand number or the levels, plus the Constitution modifier."""

from player_characters.classes import ClassRow
from player_characters.sheet import ability_modifier, format_modifier

from . import hit_points, numbers

_ABILITY = ("ability", "constitution")


def _level_parts(lvls):
    """Group runs of one class with the same value into detail parts."""
    parts = []
    run = None
    for lv in lvls:
        if lv.pending:
            key = (lv.class_name, "pending")
        elif lv.method is None:
            key = (lv.class_name, "nodie")
        elif lv.method == "hand":
            key = (lv.class_name, "hand")
        else:
            key = (lv.class_name, lv.value)
        if run and run[0] == key:
            run[2] = lv.class_level
        else:
            run = [key, lv.class_level, lv.class_level]
            parts.append(run)
    text = []
    for (name, kind), start, end in parts:
        span = f"{start}" if start == end else f"{start} to {end}"
        if kind == "pending":
            text.append(f"{name} {span} not chosen yet")
        elif kind == "nodie":
            text.append(f"{name} {span} (no hit die)")
        elif kind == "hand":
            text.append(f"{name} {span} by hand")
        else:
            each = "" if start == end else " each"
            text.append(f"{name} {span} ({kind}{each})")
    return text


def _detail(parts):
    return ", ".join(parts)


def _con_change(ctx):
    """Return the change in the Constitution modifier from counted post-switch picks."""
    worked = ctx.worked.get(_ABILITY)
    if worked is None or worked.total is None:
        return 0
    gathered = ctx.gathered.get(_ABILITY, ())
    removed = 0
    for entry, line in zip(gathered, worked.effects, strict=False):
        if line.counted and line.amount and entry[0].counts_on_hand:
            removed += line.amount
    if not removed:
        return 0
    return ability_modifier(worked.total) - ability_modifier(worked.total - removed)


def _new_levels(lvls):
    counts = {}
    for lv in lvls:
        if lv.method not in (None, "hand", hit_points.FIRST) and lv.character_class is not None:
            counts[lv.character_class.pk] = counts.get(lv.character_class.pk, 0) + 1
        elif lv.pending and lv.character_class is not None:
            counts[lv.character_class.pk] = counts.get(lv.character_class.pk, 0) + 1
    return counts or None


def _hand(ctx, lvls):
    con = ctx.modifiers.get("constitution")
    parts = _level_parts(lvls)
    chosen = [lv for lv in lvls if lv.method not in (None, "hand") and lv.value is not None]
    hand_count = sum(1 for lv in lvls if lv.method == "hand")
    delta = _con_change(ctx)
    value = ctx.character.max_hp
    if chosen or delta:
        if con is None:
            value = None
        else:
            value += sum(max(1, lv.value + con) for lv in chosen)
            value += delta * hand_count
    if con is not None and chosen:
        parts.append(f"Con {format_modifier(con)} x {len(chosen)}")
    if delta and hand_count:
        parts.append(f"Con change {format_modifier(delta)} x {hand_count}")
    return numbers.Base(
        value=value,
        label=numbers.BY_HAND,
        kind=numbers.HAND,
        detail=_detail(parts) if chosen or any(lv.pending for lv in lvls) else "",
        new_levels=_new_levels(lvls),
    )


def _computed(ctx, lvls):
    con = ctx.modifiers.get("constitution")
    parts = _level_parts(lvls)
    blocked = con is None or not lvls or any(lv.pending or lv.value is None for lv in lvls)
    value = None if blocked else sum(max(1, lv.value + con) for lv in lvls)
    if con is not None and lvls:
        parts.append(f"Con {format_modifier(con)} x {len(lvls)}")
    return numbers.Base(
        value=value, label="From levels", kind=numbers.COMPUTED, detail=_detail(parts)
    )


def _rows(ctx):
    """Class rows from the build state, so no query runs."""
    character = ctx.character
    if not any(lv.is_first for lv in ctx.state.levels):
        return None  # custom or no first class: read the class rows
    return [
        ClassRow(
            lv.character_class,
            (character.char_class if lv.is_first else lv.character_class.name),
            lv.level,
            lv.is_first,
        )
        for lv in ctx.state.levels
    ]


def base(ctx, key):
    character = ctx.character
    lvls = hit_points.levels(character, build=ctx.state, rows=_rows(ctx))
    if hit_points.has_hand_number(character, build=ctx.state):
        return _hand(ctx, lvls)
    return _computed(ctx, lvls)

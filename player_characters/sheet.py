"""Helpers for the character sheet: ability modifiers, passive Perception and XP progress."""

from dataclasses import dataclass

from items.models import Item
from items.weights import format_item_weight, format_weight, item_weight_exact, item_weight_total
from ledger.coins import display_parts, format_coins
from ledger.services import coin_balance, held_coins, held_items, item_quantities

from . import classes
from .life import can_act
from .models import ABILITIES, ABILITY_GROUPS, CharacterLevelChange
from .xp_levels import MAX_LEVEL, level_for_xp, next_threshold, progress_fraction

DASH = "—"
MINUS = "−"

ABILITY_FIELDS = {name for name, _abbr, _label in ABILITIES}


def edit_current_values(form):
    """Display text for the saved value of each field on the character edit form.

    The values come from form.saved_values (or form.initial), which hold the
    record as saved. A failed is_valid() has already copied the submitted
    values onto form.instance, so the instance is never safe to read here.
    """
    values = {}
    for name, value in getattr(form, "saved_values", form.initial).items():
        if name not in form.fields:
            continue
        if name in ABILITY_FIELDS:
            modifier = format_modifier(ability_modifier(value))
            values[name] = f"{value} ({modifier})" if value is not None else DASH
        elif value is None:
            values[name] = DASH
        elif isinstance(value, str):
            values[name] = value.strip() or DASH
        else:
            values[name] = str(value)
    return values


def ability_modifier(score):
    """D&D modifier for a score, or None when the score is blank."""
    if score is None:
        return None
    return (score - 10) // 2


def format_modifier(mod):
    if mod is None:
        return DASH
    return f"+{mod}" if mod >= 0 else f"{MINUS}{-mod}"


def combat_numbers(character, *, build=None):
    """The worked AC, max HP, passive Perception and initiative (int, or None when blank)."""
    from character_build import numbers

    worked = numbers.sheet_numbers(character, build=build)
    return {
        "ac": worked[("ac", "")].total,
        "max_hp": worked[("max_hp", "")].total,
        "passive_perception": worked[("passive_perception", "")].total,
        "initiative": worked[("initiative", "")].total,
        "initiative_advantage": worked[("initiative", "")].advantage,
    }


def initiative_label(combat, *, short=False):
    """The worked initiative as a signed modifier, with advantage marked. Blank is a dash."""
    total = combat["initiative"]
    if total is None:
        return None if short else DASH
    text = format_modifier(total)
    if combat["initiative_advantage"]:
        text += " adv." if short else " (advantage)"
    return text


def passive_perception_label(bonus):
    if bonus is None:
        return DASH
    sign = "+" if bonus >= 0 else MINUS
    return f"{10 + bonus} (10 {sign} {abs(bonus)})"


def ability_rows(character):
    """Return the six ability rows, with the worked scores."""
    from character_build import numbers

    scores = numbers.ability_scores(character)
    rows = []
    for field, abbr, label in ABILITIES:
        score = scores[field]
        rows.append(
            {
                "field": field,
                "abbr": abbr,
                "label": label,
                "score": DASH if score is None else score,
                "modifier": format_modifier(ability_modifier(score)),
            }
        )
    return rows


def ability_groups(character):
    """The six ability scores grouped into Physical and Mental, in ABILITIES order.

    Built from ``ability_rows`` so every caller shares one row per ability.
    Returns [{"name": "Physical", "abilities": [row, row, row]}, ...].
    """
    rows = {row["field"]: row for row in ability_rows(character)}
    groups = []
    for group_name, fields in ABILITY_GROUPS:
        groups.append({"name": group_name, "abilities": [rows[field] for field in fields]})
    return groups


def xp_progress(character):
    """XP progress for the sheet, or None when XP is blank.

    The bar is driven by XP alone. The stored level only drives the
    "level up ready" badge and the max-level check. The app never
    changes the level itself.
    """
    if character.xp is None:
        return None
    xp = character.xp
    level = character.level
    xp_level = level_for_xp(xp)
    threshold = next_threshold(xp)
    # "Max level" follows the stored level. A blank level falls back to XP.
    # A stored level below 20 with 355,000+ XP still gets the badge.
    if level is None:
        is_max = threshold is None
    else:
        is_max = level >= MAX_LEVEL
    level_up_ready = level is not None and level < xp_level
    progress = {
        "xp": xp,
        "xp_level": xp_level,
        "next_level": None if threshold is None else xp_level + 1,
        "next_threshold": threshold,
        "percent": int(progress_fraction(xp) * 100),
        "is_max": is_max,
        "level_up_ready": level_up_ready,
        "level_up_to": xp_level,
        "can_change": can_act(character),
    }
    if threshold is not None:
        progress["xp_label"] = f"{xp:,} / {threshold:,} XP to level {xp_level + 1}"
    else:
        progress["xp_label"] = f"{xp:,} XP (level {MAX_LEVEL} reached)"
    progress["level_up_slots"] = []
    progress["level_up_new_class"] = False
    if level_up_ready and progress["can_change"]:
        _add_level_up_slots(progress, character, level, xp_level)
    progress["celebration"] = lambda: _celebration_text(character)
    return progress


def _add_level_up_slots(progress, character, level, xp_level):
    """Add one class select per gained level when there is a choice of class."""
    choices = classes.level_up_choices(character)
    if len(choices) < 2:
        return
    options = []
    for choice in choices:
        value = "first" if choice.is_first else str(choice.character_class.pk)
        label = f"{choice.name} (new class)" if choice.level == 0 else choice.name
        options.append({"value": value, "label": label})
    progress["level_up_slots"] = [
        {"level": n, "name": f"class_for_{n}", "options": options}
        for n in range(level + 1, xp_level + 1)
    ]
    progress["level_up_new_class"] = any(c.level == 0 for c in choices)


def _celebration_text(character):
    """The class the newest level up went into, for a character with added classes."""
    if not character.added_classes.exists():
        return ""
    change = (
        character.level_changes.filter(
            kind=CharacterLevelChange.Kind.LEVEL_UP, total_after=character.level
        )
        .order_by("-pk")
        .first()
    )
    if change is None:
        return ""
    if change.class_name:
        for row in classes.class_rows(character):
            if row.name == change.class_name:
                return f"{row.name} {row.level}"
    return classes.class_summary(character)


@dataclass(frozen=True)
class InventoryRow:
    item: Item
    owned: int
    held: int

    @property
    def available(self):
        return self.owned - self.held


@dataclass(frozen=True)
class CoinSummary:
    owned: int
    held: int

    @property
    def available(self):
        return self.owned - self.held

    @property
    def parts(self):
        return list(zip(("pp", "gp", "sp", "cp"), display_parts(self.owned), strict=True))

    @property
    def has_holds(self):
        return self.held > 0


def inventory_rows(character):
    """Owned items (retired included), ordered by item name."""
    owned = {i: q for i, q in item_quantities(character).items() if q > 0}
    if not owned:
        return []
    held = held_items(character)
    items = Item.objects.filter(pk__in=owned).order_by("name", "pk")
    return [InventoryRow(item=i, owned=owned[i.pk], held=held.get(i.pk, 0)) for i in items]


def coin_summary(character):
    return CoinSummary(owned=coin_balance(character), held=held_coins(character))


def inventory_values(rows):
    """Compute base value and weight for each inventory row, in one pass.

    Reads already-fetched Item attributes (no extra queries). Returns a list of
    dicts parallel to ``rows`` with keys:
    value_cp, value_text, value_per_unit_text,
    weight_hundredths, weight_text, weight_rate_text.
    """
    out = []
    for row in rows:
        item = row.item
        units = row.owned

        # --- value (total and per-unit) ---
        if item.is_stacked:
            per_unit_cp = item.value_cp // item.value_units
            total_cp = per_unit_cp * units
        else:
            per_unit_cp = item.value_cp
            total_cp = item.value_cp
        value_text = format_coins(total_cp) if total_cp else "no value"
        value_per_unit_text = format_coins(per_unit_cp) if per_unit_cp else "no value"

        # --- weight (total and rate) ---
        total_hundredths = item_weight_total(item, units)
        if total_hundredths is None:
            weight_text = "—"
            weight_rate_text = "—"
        else:
            exact = item_weight_exact(item, units)
            # A positive weight that rounds to 0 (e.g. one ball bearing at
            # 0.002 lb) must not display as "0 lb". Show the exact fraction
            # instead, which formats to "<0.01 lb". The carried total still
            # rounds once at the end.
            if exact is not None and exact > 0 and total_hundredths == 0:
                weight_text = format_weight(exact, precision=1)
            else:
                weight_text = format_weight(total_hundredths, precision=1)
            weight_rate_text = format_item_weight(item, precision=1)

        out.append(
            {
                "value_cp": total_cp,
                "value_text": value_text,
                "value_per_unit_text": value_per_unit_text,
                "weight_hundredths": total_hundredths,
                "weight_text": weight_text,
                "weight_rate_text": weight_rate_text,
            }
        )
    return out

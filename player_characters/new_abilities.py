"""The live panel on the new-character form: scores, modifiers and what is left."""

from collections import Counter

from django.core.exceptions import ValidationError

from character_build import ability_methods
from character_options import rules as option_rules

from .sheet import ability_modifier, format_modifier

LABELS = {key: label for key, _short, label in option_rules.ABILITIES}


def _whole(raw):
    text = str(raw if raw is not None else "").strip()
    return int(text) if text.lstrip("-").isdigit() else None


def _source(method, rules, roll):
    if method == "array":
        return list(ability_methods.STANDARD_ARRAY)
    if method == "roll" and roll is not None:
        return list(roll.totals)
    return []


def panel(method, data, *, rules, roll=None, hit_die=None):
    """Return what the panel shows for a method and the posted scores.

    Args:
        data: A mapping of ability key to the raw posted value.
        roll: The member's open ``NewCharacterRoll``, or None.
        hit_die: The class hit die, or None.
    """
    keys = ability_methods.ability_keys()
    scores = {key: _whole((data or {}).get(key)) for key in keys}
    if method == "point_buy":
        low = ability_methods.POINT_RANGE[0]
        scores = {key: low if value is None else value for key, value in scores.items()}
    rows = [
        {
            "key": key,
            "label": LABELS[key],
            "score": scores[key],
            "modifier": format_modifier(ability_modifier(scores[key])),
        }
        for key in keys
    ]
    out = {"method": method, "rows": rows, "messages": [], "worked": []}
    given = {key: value for key, value in scores.items() if value is not None}
    status = []
    if method == "point_buy":
        budget = rules.point_buy_budget
        spent = ability_methods.point_cost(given)
        out.update(budget=budget, spent=spent, left=budget - spent)
        status.append(f"{budget - spent} of {budget} points left.")
    source = _source(method, rules, roll)
    if source:
        left = Counter(source) - Counter(given.values())
        unassigned = sorted(left.elements(), reverse=True)
        out["unassigned"] = unassigned
        status.append(
            "Numbers left: " + ", ".join(str(n) for n in unassigned) + "."
            if unassigned
            else "Every number is assigned."
        )
    if method and len(given) == len(keys):
        try:
            ability_methods.validate(
                method, given, rules=rules, roll=roll if method == "roll" else None
            )
        except ValidationError as exc:
            out["messages"] = list(exc.messages)
    out["worked"] = _worked(scores, hit_die)
    status.extend(out["messages"])
    out["status_text"] = " ".join(status) or "Scores updated."
    return out


def _worked(scores, hit_die):
    lines = []
    dex, con, strength = scores["dexterity"], scores["constitution"], scores["strength"]
    if dex is not None:
        mod = ability_modifier(dex)
        lines.append(f"AC with no armor: 10 + Dex = {10 + mod}")
    if strength is not None:
        lines.append(f"Carrying capacity: 15 x Strength = {15 * strength} lb")
    if con is not None and hit_die:
        mod = ability_modifier(con)
        lines.append(f"Max HP at level 1: d{hit_die} + Con = {hit_die + mod}")
    return lines

"""Live numbers on a play copy: the stored base plus the deltas of the states that are on.

Pure functions on the snapshot and the state dicts. No database.
"""

import copy

from character_options import effects, rules
from player_characters.sheet import DASH, MINUS, ability_modifier, format_modifier

NO_USES = "No uses left"
_SAVE_LABELS = {label: key for key, label in rules.SAVES}
_SKILL_LABELS = {label: key for key, label, _ability in rules.SKILLS}


def _picked_option(pick, state):
    key = (state.get("picked") or {}).get(pick["feature"])
    return next((option for option in pick["options"] if option["key"] == key), None)


def _active_picks(snapshot, state):
    on = set(state.get("on") or [])
    switches = {entry["feature"]: entry["key"] for entry in snapshot.get("states", [])}
    for pick in snapshot.get("picks", []):
        feature = pick["feature"]
        if feature not in switches or switches[feature] in on:
            option = _picked_option(pick, state)
            if option is not None:
                yield pick, option


def live_deltas(snapshot, state):
    """Return deltas from active states and applicable picks."""
    on = set(state.get("on") or [])
    found = [
        delta
        for entry in snapshot.get("states", [])
        if entry["key"] in on
        for delta in entry.get("deltas", [])
    ]
    for _, option in _active_picks(snapshot, state):
        found.extend(option.get("deltas", []))
    return found


def _pick_row(pick, state):
    chosen = _picked_option(pick, state)
    return {
        **pick,
        "chosen": chosen,
        "deltas": ", ".join(delta_text(d) for d in (chosen or {}).get("deltas", [])),
    }


def pick_rows(snapshot, state):
    """Choices made separately from spending a use or switching on a state."""
    boxes = {box["key"] for box in snapshot.get("boxes", [])}
    switches = {entry["feature"] for entry in snapshot.get("states", [])}
    attached = boxes | switches
    return [
        _pick_row(pick, state)
        for pick in snapshot.get("picks", [])
        if pick["timing"] == "long_rest"
        or (pick["timing"] == "use" and pick["feature"] not in attached)
    ]


def box_picks(snapshot, state):
    """Index choices made when spending a use on a feature without a switch."""
    boxes = {box["key"] for box in snapshot.get("boxes", [])}
    switches = {entry["feature"] for entry in snapshot.get("states", [])}
    eligible = boxes - switches
    return {
        pick["feature"]: _pick_row(pick, state)
        for pick in snapshot.get("picks", [])
        if pick["timing"] == "use" and pick["feature"] in eligible
    }


def picked_tools(snapshot, state):
    return [
        {"label": f"{option['label']} ({pick['label']})"}
        for pick, option in _active_picks(snapshot, state)
        if option["key"] in rules.TOOL_KEYS
    ]


def _parse_modifier(text):
    """Invert ``format_modifier``: "+3" gives 3, a minus sign gives a negative, a dash None."""
    if not isinstance(text, str) or text == DASH:
        return None
    try:
        return -int(text[1:]) if text.startswith(MINUS) else int(text)
    except ValueError:
        return None


def _add(value, amount):
    return None if value is None else value + amount


def _add_text(text, amount):
    return format_modifier(_add(_parse_modifier(text), amount))


def _apply(ref, delta):
    target, key = delta.get("target"), delta.get("key", "")
    amount = delta.get("amount", 0)
    advantage = bool(delta.get("advantage"))
    if target == "ac" and "ac" in ref:
        ref["ac"] = _add(ref["ac"], amount)
    elif target == "passive_perception" and "passive_perception" in ref:
        ref["passive_perception"] = _add(ref["passive_perception"], amount)
    elif target == "initiative" and "initiative" in ref:
        ref["initiative"] = _add_text(ref["initiative"], amount)
    elif target == "ability":
        for row in ref.get("abilities", []):
            if row["key"] == key:
                row["score"] = _add(row["score"], amount)
                row["modifier"] = format_modifier(ability_modifier(row["score"]))
    elif target in ("save", "skill"):
        names = _SAVE_LABELS if target == "save" else _SKILL_LABELS
        for row in ref.get("saves" if target == "save" else "skills", []):
            if names.get(row["label"]) == key:
                row["modifier"] = _add_text(row["modifier"], amount)
                if advantage:
                    row["advantage"] = True


def shown_reference(reference, deltas):
    """Return a deep copy of ``reference`` with the deltas added."""
    shown = copy.deepcopy(reference)
    for delta in deltas:
        _apply(shown, delta)
    return shown


def delta_text(delta):
    """Return one delta in plain words, such as "AC +4"."""
    if delta.get("advantage"):
        return effects.describe(
            {"target": delta["target"], "key": delta.get("key", ""), "amount": "advantage"}
        )
    return effects.describe(
        {
            "target": delta["target"],
            "key": delta.get("key", ""),
            "amount": "fixed",
            "value": delta.get("amount", 0),
        }
    )


def state_rows(snapshot, state):
    """Return one dict per state for the switch section of the play copy."""
    on = set(state.get("on") or [])
    spent = state.get("spent") or {}
    boxes = {b["key"]: b for b in snapshot.get("boxes", [])}
    rows = []
    for entry in snapshot.get("states", []):
        box = boxes.get(entry.get("box"))
        is_on = entry["key"] in on
        left = None if box is None else box["count"] - int(spent.get(box["key"], 0))
        options = []
        for pick in snapshot.get("picks", []):
            if pick["feature"] == entry["feature"] and pick["timing"] == "use":
                options = [{"key": o["key"], "label": o["label"]} for o in pick["options"]]
        rows.append(
            {
                "key": entry["key"],
                "label": entry["label"],
                "feature": box["label"] if box else "",
                "on": is_on,
                "left": left,
                "count": None if box is None else box["count"],
                "can_turn_on": is_on or left is None or left >= 1,
                "no_uses": NO_USES,
                "deltas": ", ".join(delta_text(d) for d in entry.get("deltas", [])),
                "options": options,
                "picked": (state.get("picked") or {}).get(entry["feature"], ""),
            }
        )
    return rows

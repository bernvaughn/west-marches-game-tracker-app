"""Rests on a play copy: pure functions on the state dict and the snapshot dict."""

import copy
import re

SHORT = frozenset({"short", "short_or_long"})
SHORT_ONE = frozenset({"short_one"})
LONG = SHORT | SHORT_ONE | {"long"}
LONG_DICE = frozenset({"long_dice"})
DAWN = frozenset({"dawn"})
HP_GAIN_MAX = 999
HIT_DICE = "hit_dice"
REST_CHOICES = (
    {
        "key": "short",
        "label": "Short rest",
        "confirm": "Take a short rest",
        "effect": (
            "Pact Magic slots and short-rest uses come back."
            " Pools such as Rage get one use back."
            " Spend hit dice and add the HP you rolled."
        ),
    },
    {
        "key": "long",
        "label": "Long rest",
        "confirm": "Take a long rest",
        "effect": (
            "HP, all spell slots, uses and hit dice come back. Temp HP and death saves clear."
            " Uses that come back after a number of long rests count down by one."
        ),
    },
    {
        "key": "new_day",
        "label": "New day",
        "confirm": "Start a new day",
        "effect": "Uses that come back at dawn are restored.",
    },
)


def _boxes(snapshot):
    return snapshot.get("boxes", [])


def _restore(state, snapshot, recharges):
    spent = state.get("spent", {})
    for box in _boxes(snapshot):
        if box.get("recharge") in recharges:
            spent.pop(box["key"], None)


def _restore_one(state, snapshot, recharges):
    spent = state.get("spent", {})
    for box in _boxes(snapshot):
        if box.get("recharge") in recharges:
            key = box["key"]
            used = int(spent.get(key, 0))
            if used > 1:
                spent[key] = used - 1
            else:
                spent.pop(key, None)


def _count_down(state, snapshot):
    spent = state.setdefault("spent", {})
    wait = state.setdefault("wait", {})
    for box in _boxes(snapshot):
        if box.get("recharge") not in LONG_DICE:
            continue
        key = box["key"]
        left = int(wait.get(key, 0)) - 1
        if left > 0:
            wait[key] = left
        else:
            wait.pop(key, None)
            spent.pop(key, None)


def spend_with_wait(state, box_key, count, wait):
    """Spend one use. When that was the last use, the box waits ``wait`` long rests."""
    state = copy.deepcopy(state)
    spent = state.setdefault("spent", {})
    spent[box_key] = min(count, int(spent.get(box_key, 0)) + 1)
    if spent[box_key] >= count:
        state.setdefault("wait", {})[box_key] = wait
    return state


def _die_size(box):
    found = re.fullmatch(r"hd-d(\d+)", box["key"])
    return int(found.group(1)) if found else 0


def _hit_dice(snapshot):
    return [b for b in _boxes(snapshot) if b.get("kind") == HIT_DICE]


def short_rest(state, snapshot, *, dice=None, hp_gained=0):
    """Spend the named hit dice, add the HP typed, restore short-rest boxes."""
    state = copy.deepcopy(state)
    spent = state.setdefault("spent", {})
    for box in _hit_dice(snapshot):
        used = int(spent.get(box["key"], 0))
        want = max(0, int((dice or {}).get(box["key"], 0)))
        spent[box["key"]] = used + min(want, box["count"] - used)
    state["hp"] = int(state.get("hp", 0)) + min(max(0, int(hp_gained)), HP_GAIN_MAX)
    _restore(state, snapshot, SHORT)
    _restore_one(state, snapshot, SHORT_ONE)
    return state


def long_rest(state, snapshot):
    """Restore HP, long boxes and hit dice. Clear temp HP, death saves, states and picks."""
    state = copy.deepcopy(state)
    if snapshot.get("max_hp") is not None:
        state["hp"] = snapshot["max_hp"]
    state["temp_hp"] = 0
    state["death"] = {"success": 0, "fail": 0}
    state["on"] = []
    state["picked"] = {}
    _restore(state, snapshot, LONG)
    _count_down(state, snapshot)
    dice = _hit_dice(snapshot)
    spent = state.get("spent", {})
    if snapshot.get("edition") == "2014":
        give = max(1, sum(b["count"] for b in dice) // 2)
        for box in sorted(dice, key=_die_size, reverse=True):
            used = int(spent.get(box["key"], 0))
            back = min(used, give)
            give -= back
            if used - back > 0:
                spent[box["key"]] = used - back
            else:
                spent.pop(box["key"], None)
    else:
        for box in dice:
            spent.pop(box["key"], None)
    return state


def new_day(state, snapshot):
    """Restore the boxes that come back at dawn."""
    state = copy.deepcopy(state)
    _restore(state, snapshot, DAWN)
    return state


def summary(kind, *, dice=None, hp_gained=0):
    """Return the plain text for the change row."""
    if kind == "short":
        parts = [f"{n} {key.removeprefix('hd-')}" for key, n in (dice or {}).items() if n > 0]
        if hp_gained > 0:
            parts.append(f"+{hp_gained} HP")
        return "Short rest" + (": spent " + ", ".join(parts) if parts else "")
    return {"long": "Long rest", "new_day": "New day"}[kind]


def menu(tracker, state):
    """Return what the template needs: a dawn box exists, and the hit dice left."""
    spent = state.get("spent", {})
    has_dawn = any(b.recharge in DAWN for b in tracker.boxes)
    return {
        "has_dawn": has_dawn,
        "rests": [r for r in REST_CHOICES if r["key"] != "new_day" or has_dawn],
        "hit_dice": [
            (b, b.count - int(spent.get(b.key, 0))) for b in tracker.boxes if b.kind == HIT_DICE
        ],
    }

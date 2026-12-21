"""The state of a play copy: HP, temp HP, death saves and what is spent per box."""

import copy

from core import dice

MAX_DEATH = 3


def full_state(snapshot):
    """Return the state at start: HP at max (0 without a max), nothing spent."""
    return {
        "hp": snapshot.get("max_hp") or 0,
        "temp_hp": 0,
        "death": {"success": 0, "fail": 0},
        "spent": {},
        "on": [],
        "picked": {},
        "wait": {},
    }


def left(state, box):
    """Return how many uses of a box are left."""
    return box.count - int((state.get("spent") or {}).get(box.key, 0))


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def clean(state, snapshot):
    """Return a copy of ``state`` with every number clamped to its range."""
    state = copy.deepcopy(state) if isinstance(state, dict) else {}
    max_hp = snapshot.get("max_hp")
    hp = max(0, _int(state.get("hp")))
    if max_hp is not None:
        hp = min(hp, max_hp)
    death = state.get("death") if isinstance(state.get("death"), dict) else {}
    counts = {box["key"]: box["count"] for box in snapshot.get("boxes", [])}
    spent_in = state.get("spent") if isinstance(state.get("spent"), dict) else {}
    spent = {}
    for key, value in spent_in.items():
        if key in counts:
            spent[key] = min(max(0, _int(value)), counts[key])
    on_in = state.get("on") if isinstance(state.get("on"), list) else []
    known = {s["key"] for s in snapshot.get("states", [])}
    on = [k for k in dict.fromkeys(on_in) if isinstance(k, str) and k in known]
    options = {p["feature"]: {o["key"] for o in p["options"]} for p in snapshot.get("picks", [])}
    picked_in = state.get("picked") if isinstance(state.get("picked"), dict) else {}
    picked = {f: v for f, v in picked_in.items() if f in options and v in options[f]}
    wait_in = state.get("wait") if isinstance(state.get("wait"), dict) else {}
    waiting = {
        b["key"]: b["count"] for b in snapshot.get("boxes", []) if b.get("recharge") == "long_dice"
    }
    wait = {}
    for key, value in wait_in.items():
        number = _int(value, 0)
        if key in waiting and spent.get(key) == waiting[key] and 1 <= number <= dice.HIGH:
            wait[key] = number
    return {
        "hp": hp,
        "temp_hp": max(0, _int(state.get("temp_hp"))),
        "death": {
            "success": min(max(0, _int(death.get("success"))), MAX_DEATH),
            "fail": min(max(0, _int(death.get("fail"))), MAX_DEATH),
        },
        "spent": spent,
        "on": on,
        "picked": picked,
        "wait": wait,
    }

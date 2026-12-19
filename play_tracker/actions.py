"""Pure functions on a play copy's state. None of them touches the database."""

import copy

from .state import MAX_DEATH

SUMMARY_MAX = 200


def _new(state):
    return copy.deepcopy(state)


def _clear_death_if_up(new):
    if new["hp"] > 0:
        new["death"] = {"success": 0, "fail": 0}
    return new


def damage(state, amount):
    """Temp HP takes the damage first. The rest comes off HP, down to 0."""
    new = _new(state)
    absorbed = min(new["temp_hp"], amount)
    new["temp_hp"] -= absorbed
    new["hp"] = max(0, new["hp"] - (amount - absorbed))
    return _clear_death_if_up(new)


def heal(state, amount, max_hp):
    """Raise HP. It stops at ``max_hp``; with no max there is no top."""
    new = _new(state)
    new["hp"] += amount
    if max_hp is not None:
        new["hp"] = min(new["hp"], max_hp)
    return _clear_death_if_up(new)


def set_temp(state, amount):
    """Replace temp HP with the typed number."""
    new = _new(state)
    new["temp_hp"] = amount
    return new


def spend(state, key, count):
    new = _new(state)
    new["spent"][key] = min(count, int(new["spent"].get(key, 0)) + 1)
    return new


def restore(state, key):
    new = _new(state)
    value = max(0, int(new["spent"].get(key, 0)) - 1)
    if value:
        new["spent"][key] = value
    else:
        new["spent"].pop(key, None)
    return new


def death_mark(state, which):
    new = _new(state)
    new["death"][which] = min(MAX_DEATH, new["death"][which] + 1)
    return new


def death_clear(state, which):
    new = _new(state)
    new["death"][which] = max(0, new["death"][which] - 1)
    return new


def summary(text):
    return text[:SUMMARY_MAX]

"""Pure functions on a play copy's state. None of them touches the database."""

import copy

from . import state as state_mod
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


def gain_temp(state, amount):
    """Gain temp HP. Temp HP does not stack, so keep the higher number."""
    new = _new(state)
    new["temp_hp"] = max(new["temp_hp"], amount)
    return new


def spend(state, key, count):
    return spend_many(state, key, count, 1)


def spend_many(state, key, count, amount):
    """Spend up to the number of uses left in the box."""
    new = _new(state)
    new["spent"][key] = min(count, int(new["spent"].get(key, 0)) + amount)
    return new


def restore(state, key):
    new = _new(state)
    value = max(0, int(new["spent"].get(key, 0)) - 1)
    if value:
        new["spent"][key] = value
    else:
        new["spent"].pop(key, None)
    return new


def _candidate(use, box):
    cost = use.restore_with or {}
    if cost.get("kind") == "pact_slot":
        return box.kind == "pact_slot"
    if cost.get("kind") == "spell_slot":
        return box.kind in ("spell_slot", "pact_slot") and box.level >= int(
            cost.get("min_level") or 1
        )
    if cost.get("kind") == "resource":
        return box.kind == "feature_use" and box.resource == cost["resource"] and box.key != use.key
    return False


def cost_amount(use):
    """Return the number of points, dice or slots the restore costs."""
    cost = use.restore_with or {}
    return cost["amount"] if cost.get("kind") == "resource" else 1


def can_pay(use, cost, state):
    """True when ``cost`` is a box that may pay for ``use`` and has ``amount`` left."""
    return _candidate(use, cost) and state_mod.left(state, cost) >= cost_amount(use)


def candidates(boxes, use):
    """The boxes that may pay for ``use``, in box order, whether or not they have a use left."""
    return [b for b in boxes if _candidate(use, b)]


def payers(boxes, use, state):
    """The boxes that may pay for ``use`` and have enough left."""
    return [b for b in candidates(boxes, use) if can_pay(use, b, state)]


def trade(state, use_key, cost_key, amount):
    """Spend ``amount`` of the cost box and give back one use. The view checks the rules."""
    new = _new(state)
    new["spent"][cost_key] = int(new["spent"].get(cost_key, 0)) + amount
    return restore(new, use_key)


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

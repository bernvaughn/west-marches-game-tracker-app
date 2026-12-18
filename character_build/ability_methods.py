"""Ability score methods: the array, point buy costs, labels and validation."""

from django.core.exceptions import ValidationError

from character_options import rules as option_rules

METHODS = ("roll", "array", "point_buy", "free")
METHOD_LABELS = {
    "roll": "Roll",
    "array": "Standard array",
    "point_buy": "Point buy",
    "free": "Free entry",
}
BASE_LABELS = {
    "": "Entered by hand",
    "roll": "Rolled",
    "array": "Standard array",
    "point_buy": "Point buy",
    "free": "Free entry",
}
STANDARD_ARRAY = (15, 14, 13, 12, 10, 8)
POINT_COST = {8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9}
FREE_RANGE = (1, 30)
POINT_RANGE = (8, 15)


def ability_keys():
    return [key for key, _short, _label in option_rules.ABILITIES]


def point_cost(scores):
    """Return the points that scores cost. A score outside 8 to 15 counts as 0."""
    return sum(POINT_COST.get(v, 0) for v in scores.values())


def _whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def validate(method, scores, *, rules, roll=None):
    """Return the cleaned scores: ability key to int.

    Raises:
        ValidationError: with every message. The club switches are not checked here.
    """
    if method not in METHODS:
        raise ValidationError("Choose an ability score method.")
    keys = ability_keys()
    scores = dict(scores or {})
    messages = []
    for key in keys:
        if key not in scores or scores[key] in (None, ""):
            messages.append(f"Give a score for {key.capitalize()}.")
    for extra in sorted(set(scores) - set(keys)):
        messages.append(f"Unknown ability {extra}.")
    cleaned = {}
    for key in keys:
        value = scores.get(key)
        if value in (None, ""):
            continue
        if isinstance(value, str) and value.strip().lstrip("-").isdigit():
            value = int(value)
        if not _whole(value):
            messages.append(f"{key.capitalize()} must be a whole number.")
            continue
        cleaned[key] = value
    if messages:
        raise ValidationError(messages)
    values = sorted(cleaned.values(), reverse=True)
    if method == "array" and values != sorted(STANDARD_ARRAY, reverse=True):
        listed = ", ".join(str(v) for v in STANDARD_ARRAY)
        messages.append(f"Use each of {listed} once.")
    elif method == "point_buy":
        low, high = POINT_RANGE
        for key, value in cleaned.items():
            if not low <= value <= high:
                messages.append(f"{key.capitalize()} must be {low} to {high} with point buy.")
        if not messages:
            spent = point_cost(cleaned)
            if spent > rules.point_buy_budget:
                messages.append(f"You spent {spent} of {rules.point_buy_budget} points.")
    elif method == "free":
        low, high = FREE_RANGE
        for key, value in cleaned.items():
            if not low <= value <= high:
                messages.append(f"{key.capitalize()} must be {low} to {high}.")
    elif method == "roll":
        if roll is None:
            messages.append("Roll your scores first.")
        elif values != sorted(roll.totals, reverse=True):
            messages.append("Assign each number of your roll once.")
    if messages:
        raise ValidationError(messages)
    return cleaned

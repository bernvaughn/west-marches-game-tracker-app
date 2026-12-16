"""Built-in flavour lines for downtime results that earn nothing."""

import random

BUILT_IN_LINES = (
    "The baker shrugs. 'Tomorrow, maybe.'",
    "Nothing came of it, but the day was not wasted.",
    "A quiet day. The road stays quiet too.",
    "You learn a little, and keep the rest for later.",
    "Luck looks the other way this time.",
    "The rumour turns out to be only a rumour.",
    "Some days the dice simply sit on their hands.",
    "A stranger nods at you. That is all.",
)


def builtin_line(seed) -> str:
    """Pick one built-in line. The same seed always gives the same line."""
    return random.Random(seed).choice(BUILT_IN_LINES)

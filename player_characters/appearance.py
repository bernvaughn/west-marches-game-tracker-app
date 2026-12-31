"""Plain-text formats for a character's height and weight."""


def format_height(inches):
    """Return "5 ft 2 in", "5 ft", "11 in", or "" for no value."""
    if inches is None:
        return ""
    feet, rest = divmod(inches, 12)
    if not feet:
        return f"{rest} in"
    return f"{feet} ft {rest} in" if rest else f"{feet} ft"


def format_weight(lb):
    """Return "150 lb" or "5,000 lb", or "" for no value."""
    if lb is None:
        return ""
    return f"{lb:,} lb"

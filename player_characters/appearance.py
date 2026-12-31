"""Formats and species guides for a character's height and weight."""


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


_PLURALS = {
    "Aasimar": "Aasimar",
    "Dragonborn": "Dragonborn",
    "Dwarf": "Dwarves",
    "Elf": "Elves",
    "Gnome": "Gnomes",
    "Goliath": "Goliaths",
    "Half-Elf": "Half-Elves",
    "Half-Orc": "Half-Orcs",
    "Halfling": "Halflings",
    "Human": "Humans",
    "Orc": "Orcs",
    "Tiefling": "Tieflings",
}


def appearance_guide(species):
    """Keep only complete pairs. The forms use the same text with and without JS."""
    height = (species.usual_height_min_in, species.usual_height_max_in)
    weight = (species.usual_weight_min_lb, species.usual_weight_max_lb)
    if not all(height) and not all(weight):
        return None

    name = species.name
    article = "an" if name[:1].lower() in "aeiou" else "a"
    singular = f"{article} {name}"
    plural = _PLURALS.get(name)
    subject = plural or f"{article.title()} {name}"
    parts = []
    if all(height):
        parts.append(f"{format_height(height[0])} to {format_height(height[1])} tall")
    if all(weight):
        parts.append(f"{weight[0]:,} to {format_weight(weight[1])}")
    if all(height):
        verb = "are usually" if plural else "is usually"
    else:
        verb = "usually weigh" if plural else "usually weighs"
    return {
        "text": f"{subject} {verb} {' and '.join(parts)}.",
        "note": f"That is outside the usual range for {singular}. That is fine if you like it.",
        "height": height if all(height) else None,
        "weight": weight if all(weight) else None,
    }


def outside_note(guide, height_in, weight_lb):
    if guide:
        for key, value in (("height", height_in), ("weight", weight_lb)):
            bounds = guide[key]
            if bounds and value is not None and not bounds[0] <= value <= bounds[1]:
                return guide["note"]
    return ""

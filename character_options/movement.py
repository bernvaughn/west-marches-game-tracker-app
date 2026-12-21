"""Helpers for species sizes and swim, fly and climb speeds."""

SIZES = (("tiny", "Tiny"), ("small", "Small"), ("medium", "Medium"), ("large", "Large"))
SPEED_KINDS = (("swim", "Swim"), ("fly", "Fly"), ("climb", "Climb"))
WALK = "walk"
MAX_FEET = 120


def clean_sizes(raw):
    """Return unique size keys in SIZES order, or raise ValueError."""
    if not isinstance(raw, (list, tuple)):
        raise ValueError("Sizes must be a list.")
    known = {key for key, _label in SIZES}
    found = set()
    for item in raw:
        if not isinstance(item, str):
            raise ValueError("Each size must be text.")
        key = item.strip().lower()
        if key not in known:
            raise ValueError(f"Unknown size: {item}.")
        found.add(key)
    return [key for key, _label in SIZES if key in found]


def clean_speeds(raw):
    """Return a dict of speed kind to feet or "walk", or raise ValueError."""
    if not isinstance(raw, dict):
        raise ValueError("Speeds must be a mapping.")
    known = {key for key, _label in SPEED_KINDS}
    cleaned = {}
    for kind, value in raw.items():
        if kind not in known:
            raise ValueError(f"Unknown speed: {kind}.")
        if value is None or value == "":
            continue
        if isinstance(value, str) and value.strip().lower() == WALK:
            cleaned[kind] = WALK
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"The {kind} speed must be a whole number of feet or 'walk'.")
        if not 0 <= value <= MAX_FEET:
            raise ValueError(f"The {kind} speed must be from 0 to {MAX_FEET} feet.")
        cleaned[kind] = value
    return cleaned


def size_text(sizes):
    """Return "Small or Medium" style text for stored sizes."""
    order = [key for key, _label in SIZES]
    labels = dict(SIZES)
    chosen = [labels[key] for key in order if key in (sizes or [])]
    if len(chosen) <= 1:
        return "".join(chosen)
    return ", ".join(chosen[:-1]) + " or " + chosen[-1]


def character_size(character) -> dict:
    """Return the display size, species choices and pick status."""
    species = character.species_option
    sizes = species.sizes if species else []
    labels = {key: label for key, label in SIZES if key in sizes}
    has_choice = len(labels) > 1
    picked = has_choice and character.size in labels
    return {
        "text": labels[character.size] if picked else size_text(sizes),
        "choices": list(labels.values()),
        "picked": picked,
        "needs_pick": has_choice and not picked,
    }


def speed_rows(species):
    """Return one row per set speed kind, in SPEED_KINDS order."""
    stored = species.speeds if isinstance(species.speeds, dict) else {}
    rows = []
    for kind, label in SPEED_KINDS:
        value = stored.get(kind)
        if value is None or value == "":
            continue
        equals_walk = value == WALK
        rows.append(
            {
                "kind": kind,
                "label": label,
                "feet": species.speed if equals_walk else value,
                "equals_walk": equals_walk,
            }
        )
    return rows

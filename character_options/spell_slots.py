"""Spell slot numbers from the SRD 5.2.1 Multiclass Spellcaster table (page 26)."""

SLOT_COLUMNS = ("1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th", "9th")
THIRD_CASTER_COLUMNS = SLOT_COLUMNS[:4]

# Caster level -> slots of level 1 to 9. A 0 is a dash in the SRD.
MULTICLASS_SLOTS = {
    1: (2, 0, 0, 0, 0, 0, 0, 0, 0),
    2: (3, 0, 0, 0, 0, 0, 0, 0, 0),
    3: (4, 2, 0, 0, 0, 0, 0, 0, 0),
    4: (4, 3, 0, 0, 0, 0, 0, 0, 0),
    5: (4, 3, 2, 0, 0, 0, 0, 0, 0),
    6: (4, 3, 3, 0, 0, 0, 0, 0, 0),
    7: (4, 3, 3, 1, 0, 0, 0, 0, 0),
    8: (4, 3, 3, 2, 0, 0, 0, 0, 0),
    9: (4, 3, 3, 3, 1, 0, 0, 0, 0),
    10: (4, 3, 3, 3, 2, 0, 0, 0, 0),
    11: (4, 3, 3, 3, 2, 1, 0, 0, 0),
    12: (4, 3, 3, 3, 2, 1, 0, 0, 0),
    13: (4, 3, 3, 3, 2, 1, 1, 0, 0),
    14: (4, 3, 3, 3, 2, 1, 1, 0, 0),
    15: (4, 3, 3, 3, 2, 1, 1, 1, 0),
    16: (4, 3, 3, 3, 2, 1, 1, 1, 0),
    17: (4, 3, 3, 3, 2, 1, 1, 1, 1),
    18: (4, 3, 3, 3, 3, 1, 1, 1, 1),
    19: (4, 3, 3, 3, 3, 2, 1, 1, 1),
    20: (4, 3, 3, 3, 3, 2, 2, 1, 1),
}


# Warlock level -> (number of pact slots, their slot level). SRD 5.2.1 Warlock Features table.
PACT_SLOTS = {
    1: (1, 1),
    2: (2, 1),
    3: (2, 2),
    4: (2, 2),
    5: (2, 3),
    6: (2, 3),
    7: (2, 4),
    8: (2, 4),
    9: (2, 5),
    10: (2, 5),
    11: (3, 5),
    12: (3, 5),
    13: (3, 5),
    14: (3, 5),
    15: (3, 5),
    16: (3, 5),
    17: (4, 5),
    18: (4, 5),
    19: (4, 5),
    20: (4, 5),
}

FULL, HALF, THIRD = "full_caster", "half_caster", "third_caster"


def third_caster_level(class_level):
    """Return the caster level of a one-third caster.

    It rounds up. The SRD rounds down only to combine classes, and this
    module never combines. Round up gives the third-caster class table.
    """
    return (class_level + 2) // 3


def third_caster_table():
    """Return a level table of slots for a one-third caster, rows where a count changes."""
    rows = []
    last = None
    for class_level in range(3, 21):
        slots = MULTICLASS_SLOTS[third_caster_level(class_level)][: len(THIRD_CASTER_COLUMNS)]
        if slots == last:
            continue
        last = slots
        rows.append({"level": class_level, "values": [str(n) if n else "" for n in slots]})
    return {"columns": list(THIRD_CASTER_COLUMNS), "rows": rows}


def single_class_caster_level(progression, class_level, edition):
    """Return the caster level of one class on its own, read on ``MULTICLASS_SLOTS``.

    A half caster rounds up. On the 2014 rules it has no slots at class level 1.
    A third caster has none before class level 3 and then rounds up.
    Pact Magic and no slots give 0, because Pact Magic has its own table.
    """
    if progression == FULL:
        return class_level
    if progression == HALF:
        if edition == "2014" and class_level < 2:
            return 0
        return (class_level + 1) // 2
    if progression == THIRD:
        return third_caster_level(class_level) if class_level >= 3 else 0
    return 0


def multiclass_caster_level(sources, edition):
    """Return the caster level of a character with two or more casting classes.

    ``sources`` is a list of ``(progression, class_level)`` pairs. Full levels add.
    Half levels add together and halve once: 2024 rounds up, 2014 rounds down. Third
    levels add together and divide by 3, rounded down. Pact Magic and no slots add nothing.
    """
    full = sum(level for kind, level in sources if kind == FULL)
    half = sum(level for kind, level in sources if kind == HALF)
    third = sum(level for kind, level in sources if kind == THIRD)
    half_level = (half + 1) // 2 if edition != "2014" else half // 2
    return full + half_level + third // 3

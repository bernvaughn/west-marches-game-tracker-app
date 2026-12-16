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

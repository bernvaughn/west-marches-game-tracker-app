"""Usual height and weight of each SRD species, by SRD edition.

Each value is `(height_min, height_max, weight_min, weight_max)`, height in inches and weight in
pounds. "SRD" in a comment means the SRD text gives the number. "ours" means the SRD does not, so
the club app chose it. This module has no `CLASSES`, `SPECIES` or other seed names, so the SRD
seed reads it as empty. Do not add one.
"""

SRD_APPEARANCE = {
    "2014": {
        "Aasimar": (60, 78, 110, 220),  # ours: not in the SRD
        "Dragonborn": (72, 84, 200, 300),  # height low SRD, high ours; weight ours (SRD avg 250)
        "Dwarf": (48, 60, 130, 170),  # height SRD; weight ours (SRD avg 150)
        "Elf": (60, 72, 90, 160),  # height SRD; weight ours
        "Gnome": (36, 48, 35, 45),  # height SRD; weight ours (SRD avg 40)
        "Half-Elf": (60, 72, 110, 190),  # height SRD; weight ours
        "Half-Orc": (60, 78, 150, 260),  # height low SRD, high ours; weight ours
        "Halfling": (32, 40, 35, 45),  # height ours (SRD avg 3 ft); weight ours (SRD avg 40)
        "Human": (60, 78, 110, 220),  # height low SRD, high ours; weight ours
        "Tiefling": (60, 78, 110, 220),  # ours: the SRD says "same as humans"
    },
    "2024": {
        "Aasimar": (60, 78, 110, 220),  # ours: not in the SRD
        "Dragonborn": (60, 84, 130, 320),  # height SRD; weight ours
        "Dwarf": (48, 60, 130, 170),  # height SRD; weight ours
        "Elf": (60, 72, 90, 160),  # height SRD; weight ours
        "Gnome": (36, 48, 35, 50),  # height SRD; weight ours
        "Goliath": (84, 96, 280, 400),  # height SRD; weight ours
        "Halfling": (24, 36, 25, 45),  # height SRD; weight ours
        "Human": (24, 84, 30, 250),  # height SRD (Small 2 ft to Medium 7 ft); weight ours
        "Orc": (72, 84, 180, 300),  # height SRD; weight ours
        "Tiefling": (36, 84, 40, 250),  # height SRD (Small 3 ft to Medium 7 ft); weight ours
    },
}

_BY_LOWER_NAME = {
    edition: {name.lower(): values for name, values in table.items()}
    for edition, table in SRD_APPEARANCE.items()
}


def appearance_for(name, edition):
    """Return `(height_min, height_max, weight_min, weight_max)` for a species name, or None.

    Ignore case. Use the table of `edition` first, then the other edition's table.
    """
    key = (name or "").strip().lower()
    tables = [_BY_LOWER_NAME.get(edition, {})]
    tables += [t for e, t in _BY_LOWER_NAME.items() if e != edition]
    for table in tables:
        if key in table:
            return table[key]
    return None

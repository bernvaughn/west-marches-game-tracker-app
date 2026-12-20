"""The walking speed in feet of each SRD species, by SRD edition.

Dwarf, Gnome and Halfling are 25 in SRD 5.1 (2014) and 30 in SRD 5.2.1 (2024). This module has
no `CLASSES`, `SPECIES` or other seed names, so the SRD seed reads it as empty. Do not add one.
"""

SRD_SPEEDS = {
    "2014": {
        "Dragonborn": 30,
        "Dwarf": 25,
        "Elf": 30,
        "Gnome": 25,
        "Half-Elf": 30,
        "Half-Orc": 30,
        "Halfling": 25,
        "Human": 30,
        "Tiefling": 30,
    },
    "2024": {
        "Dragonborn": 30,
        "Dwarf": 30,
        "Elf": 30,
        "Gnome": 30,
        "Goliath": 35,
        "Halfling": 30,
        "Human": 30,
        "Orc": 30,
        "Tiefling": 30,
    },
}

_BY_LOWER_NAME = {
    edition: {name.lower(): speed for name, speed in table.items()}
    for edition, table in SRD_SPEEDS.items()
}


def speed_for(name, edition):
    """Return the SRD speed for a species name (ignoring case), or None.

    Use the table of `edition` first, then the other edition's table.
    """
    key = (name or "").strip().lower()
    tables = [_BY_LOWER_NAME.get(edition, {})]
    tables += [t for e, t in _BY_LOWER_NAME.items() if e != edition]
    for table in tables:
        if key in table:
            return table[key]
    return None

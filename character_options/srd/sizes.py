"""The sizes of each SRD species, by SRD edition.

SRD 5.1 (2014) gives one size per species. In SRD 5.2.1 (2024), Human and Tiefling are Small or
Medium, chosen when you pick the species. This module has no `CLASSES`, `SPECIES` or other seed
names, so the SRD seed reads it as empty. Do not add one.
"""

SRD_SIZES = {
    "2014": {
        "Dragonborn": ["medium"],
        "Dwarf": ["medium"],
        "Elf": ["medium"],
        "Gnome": ["small"],
        "Half-Elf": ["medium"],
        "Half-Orc": ["medium"],
        "Halfling": ["small"],
        "Human": ["medium"],
        "Tiefling": ["medium"],
    },
    "2024": {
        "Dragonborn": ["medium"],
        "Dwarf": ["medium"],
        "Elf": ["medium"],
        "Gnome": ["small"],
        "Goliath": ["medium"],
        "Halfling": ["small"],
        "Human": ["small", "medium"],
        "Orc": ["medium"],
        "Tiefling": ["small", "medium"],
    },
}

_BY_LOWER_NAME = {
    edition: {name.lower(): sizes for name, sizes in table.items()}
    for edition, table in SRD_SIZES.items()
}


def sizes_for(name, edition):
    """Return a new list of SRD sizes for a species name (ignoring case), or None.

    Use the table of `edition` first, then the other edition's table.
    """
    key = (name or "").strip().lower()
    tables = [_BY_LOWER_NAME.get(edition, {})]
    tables += [t for e, t in _BY_LOWER_NAME.items() if e != edition]
    for table in tables:
        if key in table:
            return list(table[key])
    return None

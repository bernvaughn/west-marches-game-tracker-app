"""The hit die of each SRD class.

SRD 5.1 and SRD 5.2.1 agree on all twelve. This module has no `CLASSES`, `SPECIES`
or other seed names, so the SRD seed reads it as empty. Do not add one.
"""

SRD_HIT_DICE = {
    "Barbarian": 12,
    "Bard": 8,
    "Cleric": 8,
    "Druid": 8,
    "Fighter": 10,
    "Monk": 8,
    "Paladin": 10,
    "Ranger": 10,
    "Rogue": 8,
    "Sorcerer": 6,
    "Warlock": 8,
    "Wizard": 6,
}

_BY_LOWER_NAME = {name.lower(): die for name, die in SRD_HIT_DICE.items()}


def hit_die_for(name):
    """Return the SRD hit die for a class name (ignoring case), or None."""
    return _BY_LOWER_NAME.get((name or "").strip().lower())

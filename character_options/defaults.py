"""Default character option lists, seeded per club."""

DEFAULT_CLASSES = (
    "Barbarian",
    "Bard",
    "Cleric",
    "Druid",
    "Fighter",
    "Monk",
    "Paladin",
    "Ranger",
    "Rogue",
    "Sorcerer",
    "Warlock",
    "Wizard",
)

DEFAULT_SPECIES = (
    "Aasimar",
    "Dragonborn",
    "Dwarf",
    "Elf",
    "Gnome",
    "Goliath",
    "Half-Elf",
    "Half-Orc",
    "Halfling",
    "Human",
    "Orc",
    "Tiefling",
)

SPECIES_EDITIONS = {"Orc": "2024"}

DEFAULT_BACKGROUNDS = (
    "Acolyte",
    "Artisan",
    "Charlatan",
    "Criminal",
    "Entertainer",
    "Farmer",
    "Guard",
    "Guide",
    "Hermit",
    "Merchant",
    "Noble",
    "Sage",
    "Sailor",
    "Scribe",
    "Soldier",
    "Wayfarer",
)

# Names in SRD 5.1 or SRD 5.2.1. Aasimar and 12 of the backgrounds are in neither.
SRD_CLASSES = DEFAULT_CLASSES
SRD_SPECIES = tuple(n for n in DEFAULT_SPECIES if n != "Aasimar")
SRD_BACKGROUNDS = ("Acolyte", "Criminal", "Sage", "Soldier")

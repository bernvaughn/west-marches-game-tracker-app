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

# Classes that suit a first character. The guided setup shows a badge on the SRD ones.
EASY_FIRST_CLASSES = ("Barbarian", "Fighter", "Rogue")

CLASS_SUMMARIES = {
    "Barbarian": "very strong, gets angry in a fight and is hard to hurt.",
    "Bard": "uses music and words to cast spells and help friends.",
    "Cleric": "gets magic from a god, heals friends and fights evil.",
    "Druid": "uses nature magic and can turn into an animal.",
    "Fighter": "tough, good with any weapon.",
    "Monk": "fast, fights with bare hands and needs no armor.",
    "Paladin": "a holy knight in heavy armor who can heal.",
    "Ranger": "a hunter, good with a bow and at home outdoors.",
    "Rogue": "quiet and quick, hits hard from hiding and picks locks.",
    "Sorcerer": "born with magic, casts strong spells.",
    "Warlock": "made a deal with a strange power to get magic.",
    "Wizard": "learns magic from books and knows many spells.",
}

SPECIES_SUMMARIES = {
    "Aasimar": "has a touch of heaven, can heal and glow with light.",
    "Dragonborn": "looks like a dragon and can breathe fire or ice.",
    "Dwarf": "short and sturdy, hard to poison, sees in the dark.",
    "Elf": "graceful, sees in the dark and does not need sleep.",
    "Gnome": "small and clever, hard to fool with magic.",
    "Goliath": "very big and strong, with the blood of giants.",
    "Half-Elf": "part human, part elf, friendly and good at many things.",
    "Half-Orc": "part human, part orc, strong and hard to knock down.",
    "Halfling": "small, brave and lucky.",
    "Human": "can be good at anything, an easy first choice.",
    "Orc": "strong and fast, keeps going when badly hurt.",
    "Tiefling": "has horns and a tail, and knows a little magic.",
}

BACKGROUND_SUMMARIES = {
    "Acolyte": "grew up in a temple and knows about gods.",
    "Artisan": "made and sold things with their hands.",
    "Charlatan": "lived by tricks, lies and fake names.",
    "Criminal": "lived by theft and knows the wrong people.",
    "Entertainer": "sang, danced or acted for a crowd.",
    "Farmer": "worked the land, strong and patient.",
    "Guard": "kept watch at a gate or wall.",
    "Guide": "grew up outdoors and knows the wild paths.",
    "Hermit": "lived alone, far from other people.",
    "Merchant": "bought and sold goods, good with coins and deals.",
    "Noble": "grew up rich, with a family name people know.",
    "Sage": "spent years with books and knows many facts.",
    "Sailor": "worked on ships and knows the sea.",
    "Scribe": "copied books and letters, careful with words.",
    "Soldier": "trained for war and fought in an army.",
    "Wayfarer": "grew up poor on the streets and learned to get by.",
}

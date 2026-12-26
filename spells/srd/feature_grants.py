"""SRD 5.2.1 spell grants of species and subclass features, as plain data.

Each row is ``(owner kind, owner name, feature name, option name or None, grants)``.
``grants`` is a list of ``(level, spell names)``. The level is the character level for a
species and the class level for a subclass.
"""

FEATURE_GRANTS = [
    (
        "species",
        "Elf",
        "Elven Lineage",
        "Drow",
        [
            (1, ["Dancing Lights"]),
            (3, ["Faerie Fire"]),
            (5, ["Darkness"]),
        ],
    ),
    (
        "species",
        "Elf",
        "Elven Lineage",
        "High Elf",
        [
            (1, ["Prestidigitation"]),
            (3, ["Detect Magic"]),
            (5, ["Misty Step"]),
        ],
    ),
    (
        "species",
        "Elf",
        "Elven Lineage",
        "Wood Elf",
        [
            (1, ["Druidcraft"]),
            (3, ["Longstrider"]),
            (5, ["Pass without Trace"]),
        ],
    ),
    (
        "species",
        "Gnome",
        "Gnomish Lineage",
        "Forest Gnome",
        [
            (1, ["Minor Illusion", "Speak with Animals"]),
        ],
    ),
    (
        "species",
        "Gnome",
        "Gnomish Lineage",
        "Rock Gnome",
        [
            (1, ["Mending", "Prestidigitation"]),
        ],
    ),
    (
        "species",
        "Tiefling",
        "Fiendish Legacy",
        "Abyssal",
        [
            (1, ["Poison Spray"]),
            (3, ["Ray of Sickness"]),
            (5, ["Hold Person"]),
        ],
    ),
    (
        "species",
        "Tiefling",
        "Fiendish Legacy",
        "Chthonic",
        [
            (1, ["Chill Touch"]),
            (3, ["False Life"]),
            (5, ["Ray of Enfeeblement"]),
        ],
    ),
    (
        "species",
        "Tiefling",
        "Fiendish Legacy",
        "Infernal",
        [
            (1, ["Fire Bolt"]),
            (3, ["Hellish Rebuke"]),
            (5, ["Darkness"]),
        ],
    ),
    ("species", "Tiefling", "Otherworldly Presence", None, [(1, ["Thaumaturgy"])]),
    (
        "subclass",
        "Life Domain",
        "Life Domain Spells",
        None,
        [
            (3, ["Aid", "Bless", "Cure Wounds", "Lesser Restoration"]),
            (5, ["Mass Healing Word", "Revivify"]),
            (7, ["Aura of Life", "Death Ward"]),
            (9, ["Greater Restoration", "Mass Cure Wounds"]),
        ],
    ),
    (
        "subclass",
        "Oath of Devotion",
        "Oath of Devotion Spells",
        None,
        [
            (3, ["Protection from Evil and Good", "Shield of Faith"]),
            (5, ["Aid", "Zone of Truth"]),
            (9, ["Beacon of Hope", "Dispel Magic"]),
            (13, ["Freedom of Movement", "Guardian of Faith"]),
            (17, ["Commune", "Flame Strike"]),
        ],
    ),
    (
        "subclass",
        "Draconic Sorcery",
        "Draconic Spells",
        None,
        [
            (3, ["Alter Self", "Chromatic Orb", "Command", "Dragon's Breath"]),
            (5, ["Fear", "Fly"]),
            (7, ["Arcane Eye", "Charm Monster"]),
            (9, ["Legend Lore", "Summon Dragon"]),
        ],
    ),
    (
        "subclass",
        "Fiend Patron",
        "Fiend Spells",
        None,
        [
            (3, ["Burning Hands", "Command", "Scorching Ray", "Suggestion"]),
            (5, ["Fireball", "Stinking Cloud"]),
            (7, ["Fire Shield", "Wall of Fire"]),
            (9, ["Geas", "Insect Plague"]),
        ],
    ),
    (
        "subclass",
        "Circle of the Land",
        "Circle of the Land Spells",
        "Arid Land",
        [
            (3, ["Blur", "Burning Hands", "Fire Bolt"]),
            (5, ["Fireball"]),
            (7, ["Blight"]),
            (9, ["Wall of Stone"]),
        ],
    ),
    (
        "subclass",
        "Circle of the Land",
        "Circle of the Land Spells",
        "Polar Land",
        [
            (3, ["Fog Cloud", "Hold Person", "Ray of Frost"]),
            (5, ["Sleet Storm"]),
            (7, ["Ice Storm"]),
            (9, ["Cone of Cold"]),
        ],
    ),
    (
        "subclass",
        "Circle of the Land",
        "Circle of the Land Spells",
        "Temperate Land",
        [
            (3, ["Misty Step", "Shocking Grasp", "Sleep"]),
            (5, ["Lightning Bolt"]),
            (7, ["Freedom of Movement"]),
            (9, ["Tree Stride"]),
        ],
    ),
    (
        "subclass",
        "Circle of the Land",
        "Circle of the Land Spells",
        "Tropical Land",
        [
            (3, ["Acid Splash", "Ray of Sickness", "Web"]),
            (5, ["Stinking Cloud"]),
            (7, ["Polymorph"]),
            (9, ["Insect Plague"]),
        ],
    ),
]

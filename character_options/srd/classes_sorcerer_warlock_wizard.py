"""SRD 5.2.1 data for the Sorcerer, Warlock and Wizard classes and their SRD subclasses.

Source: System Reference Document 5.2.1 (SRD_CC_v5.2.1.pdf), (c) Wizards of the Coast LLC,
licensed under CC-BY-4.0 (https://creativecommons.org/licenses/by/4.0/).
Pages read: Sorcerer 64-69 and Draconic Sorcery 69-70; Warlock 70-74 and Fiend Patron 76;
Wizard 77-79 and Evoker 82. Descriptions are short summaries, not the SRD text.
Uses, rests and class-table columns are fields. Spell lists, spell slots and other scaling
numbers stay as text.
"""

from character_options.srd import (
    SrdClass,
    SrdFeature,
    SrdOption,
    SrdSubclass,
    max_hp_per_class_level,
)

ASI_FROM = ("origin", "general")


def RES(damage_type):
    return ({"target": "resistance", "key": damage_type, "amount": "resistance"},)


def _armor(*keys):
    return tuple({"target": "armor_training", "key": key, "amount": "proficient"} for key in keys)


def _train(*keys):
    return tuple({"target": "weapon_training", "key": key, "amount": "proficient"} for key in keys)


_ARMOR = {"Sorcerer": (), "Warlock": ("light",), "Wizard": ()}
_TRAINING = {"Sorcerer": ("simple",), "Warlock": ("simple",), "Wizard": ("simple",)}


def _table(columns, *rows):
    return {
        "columns": list(columns),
        "rows": [{"level": r[0], "values": list(r[1:])} for r in rows],
    }


def _asi(level):
    return SrdFeature(
        "Ability Score Improvement" if level == 4 else f"Ability Score Improvement (level {level})",
        level,
        "Gain the Ability Score Improvement feat or another feat you qualify for.",
        choice_kind="feat",
        choice_count=1,
        choice_from=ASI_FROM,
    )


def _core(cls, die, saves, skills, weapons, armor):
    return SrdFeature(
        f"Core {cls} Traits",
        1,
        f"Hit Point Die d{die} per {cls} level. Weapons: {weapons}. Armor: {armor}. "
        "Choose 2 skill proficiencies from the list.",
        grants_saves=saves,
        choice_kind="skill",
        choice_count=2,
        choice_from=skills,
        class_role="first",
        effects=_train(*_TRAINING[cls]) + _armor(*_ARMOR[cls]),
    )


def _epic_boon(recommended_pick):
    return SrdFeature(
        "Epic Boon",
        19,
        "Gain an Epic Boon feat or another feat you qualify for.",
        choice_kind="feat",
        choice_count=1,
        choice_from=("epic_boon",),
        recommended_pick=recommended_pick,
    )


METAMAGIC_OPTIONS = (
    SrdOption(
        "Careful Spell",
        "1 Sorcery Point. Chosen creatures, up to your Charisma modifier, "
        "automatically succeed on their saves against your spell and take no damage on a success.",
    ),
    SrdOption(
        "Distant Spell",
        "1 Sorcery Point. Double the range of a spell with range 5 feet or more, "
        "or give a Touch spell a range of 30 feet.",
    ),
    SrdOption(
        "Empowered Spell",
        "1 Sorcery Point. Reroll up to your Charisma modifier of the damage dice. "
        "You can use it with another Metamagic option.",
    ),
    SrdOption(
        "Extended Spell",
        "1 Sorcery Point. Double the duration of a spell of 1 minute or longer, up to 24 hours. "
        "You have Advantage on saves to keep Concentration on it.",
    ),
    SrdOption(
        "Heightened Spell",
        "2 Sorcery Points. One target of a spell with a saving throw has Disadvantage on its save.",
    ),
    SrdOption(
        "Quickened Spell",
        "2 Sorcery Points. Cast a spell with an action casting time as a Bonus Action. "
        "You cannot have cast a level 1+ spell this turn.",
    ),
    SrdOption(
        "Seeking Spell",
        "1 Sorcery Point. Reroll a missed spell attack roll and use the new roll. "
        "You can use it with another Metamagic option.",
    ),
    SrdOption(
        "Subtle Spell",
        "1 Sorcery Point. Cast a spell without Verbal, Somatic or Material components, "
        "except costly or consumed Material components.",
    ),
    SrdOption(
        "Transmuted Spell",
        "1 Sorcery Point. Change a spell's damage type between Acid, Cold, Fire, Lightning, "
        "Poison and Thunder.",
    ),
    SrdOption(
        "Twinned Spell",
        "1 Sorcery Point. Raise the effective level of a spell by 1 so it can target one "
        "more creature, when a higher slot adds a target.",
    ),
)


def _metamagic(name, level, text):
    return SrdFeature(
        name,
        level,
        text,
        choice_kind="option",
        choice_count=2,
        options=METAMAGIC_OPTIONS,
    )


INVOCATION_OPTIONS = (
    SrdOption(
        "Agonizing Blast",
        "Level 2+ Warlock, a damaging Warlock cantrip. Add Charisma modifier to that "
        "cantrip's damage. Repeatable with a different cantrip.",
    ),
    SrdOption("Armor of Shadows", "Cast Mage Armor on yourself without a spell slot."),
    SrdOption("Ascendant Step", "Level 5+ Warlock. Cast Levitate on yourself without a slot."),
    SrdOption(
        "Devil's Sight",
        "Level 2+ Warlock. See normally in Dim Light and Darkness within 120 feet.",
    ),
    SrdOption(
        "Devouring Blade",
        "Level 12+ Warlock, Thirsting Blade. Its Extra Attack gives two extra attacks.",
    ),
    SrdOption("Eldritch Mind", "Advantage on Constitution saves to keep Concentration."),
    SrdOption(
        "Eldritch Smite",
        "Level 5+ Warlock, Pact of the Blade. Once per turn, spend a Pact Magic slot on a "
        "pact weapon hit for extra Force damage and possibly Prone.",
    ),
    SrdOption(
        "Eldritch Spear",
        "Level 2+ Warlock, a damaging Warlock cantrip with range 10+ feet. Add 30 feet "
        "per Warlock level to its range. Repeatable.",
    ),
    SrdOption(
        "Fiendish Vigor",
        "Level 2+ Warlock. Cast False Life on yourself without a slot, at maximum "
        "temporary Hit Points.",
    ),
    SrdOption(
        "Gaze of Two Minds",
        "Level 5+ Warlock. Touch a willing creature and perceive through its senses, "
        "kept up with Bonus Actions.",
    ),
    SrdOption(
        "Gift of the Depths",
        "Level 5+ Warlock. Breathe underwater, gain a Swim Speed, and cast Water Breathing "
        "once per Long Rest.",
    ),
    SrdOption(
        "Gift of the Protectors",
        "Level 9+ Warlock, Pact of the Tome. Names in your Book of Shadows drop to 1 Hit "
        "Point instead of 0, once per Long Rest.",
    ),
    SrdOption(
        "Investment of the Chain Master",
        "Level 5+ Warlock, Pact of the Chain. Your familiar gains a Fly or Swim Speed, quick "
        "attacks, Necrotic or Radiant damage, your save DC and Resistance.",
    ),
    SrdOption(
        "Lessons of the First Ones",
        "Level 2+ Warlock. Gain one Origin feat. Repeatable with a different feat.",
    ),
    SrdOption(
        "Lifedrinker",
        "Level 9+ Warlock, Pact of the Blade. Once per turn, extra 1d6 damage on a pact "
        "weapon hit and spend a Hit Point Die to heal.",
    ),
    SrdOption("Mask of Many Faces", "Level 2+ Warlock. Cast Disguise Self without a slot."),
    SrdOption("Master of Myriad Forms", "Level 5+ Warlock. Cast Alter Self without a slot."),
    SrdOption("Misty Visions", "Level 2+ Warlock. Cast Silent Image without a slot."),
    SrdOption(
        "One with Shadows",
        "Level 5+ Warlock. In Dim Light or Darkness, cast Invisibility on yourself without a slot.",
    ),
    SrdOption("Otherworldly Leap", "Level 2+ Warlock. Cast Jump on yourself without a slot."),
    # Not modelled: Pact of the Blade trains any pact weapon, so it adds no weapon_training.
    SrdOption(
        "Pact of the Blade",
        "Conjure or bond a pact weapon. Use Charisma for its attacks and change its damage "
        "type to Necrotic, Psychic or Radiant.",
    ),
    SrdOption(
        "Pact of the Chain",
        "Learn Find Familiar and cast it without a slot, with special familiar forms. "
        "Your familiar can attack in place of one of your attacks.",
    ),
    SrdOption(
        "Pact of the Tome",
        "Conjure a Book of Shadows after a rest, with three cantrips and two level 1 "
        "rituals from any class list. It works as a Spellcasting Focus.",
    ),
    SrdOption(
        "Repelling Blast",
        "Level 2+ Warlock, a Warlock attack cantrip. Push a Large or smaller target up to "
        "10 feet on a hit. Repeatable.",
    ),
    SrdOption(
        "Thirsting Blade",
        "Level 5+ Warlock, Pact of the Blade. Attack twice with your pact weapon "
        "when you take the Attack action.",
    ),
    SrdOption(
        "Visions of Distant Realms",
        "Level 9+ Warlock. Cast Arcane Eye without a slot.",
    ),
    SrdOption(
        "Whispers of the Grave",
        "Level 7+ Warlock. Cast Speak with Dead without a slot.",
    ),
    SrdOption("Witch Sight", "Level 15+ Warlock. You have Truesight with a range of 30 feet."),
)

SORCERER = SrdClass(
    "Sorcerer",
    features=(
        _core(
            "Sorcerer",
            6,
            ("constitution", "charisma"),
            ("arcana", "deception", "insight", "intimidation", "persuasion", "religion"),
            "simple weapons",
            "none",
        ),
        SrdFeature(
            "Spellcasting",
            1,
            "Cast Sorcerer spells using Charisma. Cantrips, prepared spells and spell slots "
            "grow as the Sorcerer Features table shows.",
            level_table=_table(
                ("Cantrips", "Prepared Spells"),
                (1, "4", "2"),
                (2, "4", "4"),
                (3, "4", "6"),
                (4, "5", "7"),
                (5, "5", "9"),
                (6, "5", "10"),
                (7, "5", "11"),
                (8, "5", "12"),
                (9, "5", "14"),
                (10, "6", "15"),
                (11, "6", "16"),
                (13, "6", "17"),
                (15, "6", "18"),
                (17, "6", "19"),
                (18, "6", "20"),
                (19, "6", "21"),
                (20, "6", "22"),
            ),
            effects=({"target": "spellcasting", "key": "charisma", "amount": "full_caster"},),
        ),
        SrdFeature(
            "Innate Sorcery",
            1,
            "Bonus Action: for 1 minute your spell save DC rises by 1 and you have "
            "Advantage on Sorcerer spell attack rolls. Two uses per Long Rest.",
            uses_kind="fixed",
            uses_count=2,
            recharge="long",
        ),
        SrdFeature(
            "Font of Magic",
            2,
            "You have Sorcery Points that grow with level. Convert spell slots to points, or "
            "spend points to create spell slots of level 5 or lower.",
            uses_kind="table",
            resource="sorcery_points",
            recharge="long",
            level_table=_table(
                ("Sorcery Points",),
                (2, "2"),
                (3, "3"),
                (4, "4"),
                (5, "5"),
                (6, "6"),
                (7, "7"),
                (8, "8"),
                (9, "9"),
                (10, "10"),
                (11, "11"),
                (12, "12"),
                (13, "13"),
                (14, "14"),
                (15, "15"),
                (16, "16"),
                (17, "17"),
                (18, "18"),
                (19, "19"),
                (20, "20"),
            ),
        ),
        _metamagic(
            "Metamagic",
            2,
            "Gain two Metamagic options. Spend Sorcery Points to alter your spells. "
            "Swap one option on each level up.",
        ),
        SrdFeature(
            "Sorcerer Subclass",
            3,
            "Choose a Sorcerer subclass.",
            choice_kind="subclass",
            choice_count=1,
        ),
        _asi(4),
        SrdFeature(
            "Sorcerous Restoration",
            5,
            "After a Short Rest, regain Sorcery Points up to half your Sorcerer level. "
            "Once per Long Rest.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        SrdFeature(
            "Sorcery Incarnate",
            7,
            "Use Innate Sorcery for 2 Sorcery Points when you have no uses left. While it is "
            "active, use up to two Metamagic options on a spell.",
        ),
        _asi(8),
        _metamagic(
            "Metamagic (level 10)",
            10,
            "Gain two more Metamagic options. Swap one option on each level up.",
        ),
        _asi(12),
        _asi(16),
        _metamagic(
            "Metamagic (level 17)",
            17,
            "Gain two more Metamagic options. Swap one option on each level up.",
        ),
        _epic_boon("Boon of Dimensional Travel"),
        SrdFeature(
            "Arcane Apotheosis",
            20,
            "While Innate Sorcery is active, use one Metamagic option each turn "
            "without spending Sorcery Points.",
        ),
    ),
    subclasses=(
        SrdSubclass(
            "Draconic Sorcery",
            "Your innate magic comes from the gift of a dragon.",
            features=(
                SrdFeature(
                    "Draconic Resilience",
                    3,
                    "Hit Point maximum rises by 3, then 1 per Sorcerer level. Without armor, "
                    "your base AC is 10 plus Dexterity and Charisma modifiers.",
                    effects=(
                        max_hp_per_class_level(1),
                        {
                            "target": "ac_base",
                            "amount": "ability_mod",
                            "ability": "charisma",
                            "value": 0,
                            "condition": "no_armor",
                        },
                    ),
                ),
                SrdFeature(
                    "Draconic Spells",
                    3,
                    "You always have certain spells prepared at Sorcerer levels 3, 5, 7 and 9, "
                    "such as Alter Self, Fly and Summon Dragon.",
                ),
                SrdFeature(
                    "Elemental Affinity",
                    6,
                    "Choose a damage type. You have Resistance to it, and add your Charisma "
                    "modifier to one damage roll of a spell of that type.",
                    choice_kind="option",
                    choice_count=1,
                    options=(
                        SrdOption("Acid", effects=RES("acid")),
                        SrdOption("Cold", effects=RES("cold")),
                        SrdOption("Fire", effects=RES("fire")),
                        SrdOption("Lightning", effects=RES("lightning")),
                        SrdOption("Poison", effects=RES("poison")),
                    ),
                ),
                SrdFeature(
                    "Dragon Wings",
                    14,
                    "Bonus Action: grow wings for 1 hour with a Fly Speed of 60 feet. Once per "
                    "Long Rest, or spend 3 Sorcery Points to restore it.",
                    uses_kind="fixed",
                    uses_count=1,
                    recharge="long",
                    restore_with={"kind": "resource", "resource": "sorcery_points", "amount": 3},
                ),
                SrdFeature(
                    "Dragon Companion",
                    18,
                    "Cast Summon Dragon without a Material component, and once per Long Rest "
                    "without a slot. You can drop its Concentration requirement.",
                    uses_kind="fixed",
                    uses_count=1,
                    recharge="long",
                ),
            ),
        ),
    ),
)

WARLOCK = SrdClass(
    "Warlock",
    features=(
        _core(
            "Warlock",
            8,
            ("wisdom", "charisma"),
            (
                "arcana",
                "deception",
                "history",
                "intimidation",
                "investigation",
                "nature",
                "religion",
            ),
            "simple weapons",
            "light armor",
        ),
        SrdFeature(
            "Eldritch Invocations",
            1,
            "Gain one invocation. You gain more at later levels as the Warlock Features "
            "table shows, and can swap one on each level up.",
            choice_kind="option",
            choice_count=0,
            choice_count_kind="table",
            options=INVOCATION_OPTIONS,
            level_table=_table(
                ("Eldritch Invocations",),
                (1, "1"),
                (2, "3"),
                (5, "5"),
                (7, "6"),
                (9, "7"),
                (12, "8"),
                (15, "9"),
                (18, "10"),
            ),
        ),
        SrdFeature(
            "Pact Magic",
            1,
            "Cast Warlock spells using Charisma. Slots are all one level and return after a "
            "Short or Long Rest. Cantrips and prepared spells grow with level.",
            level_table=_table(
                ("Cantrips", "Prepared Spells"),
                (1, "2", "2"),
                (2, "2", "3"),
                (3, "2", "4"),
                (4, "3", "5"),
                (5, "3", "6"),
                (6, "3", "7"),
                (7, "3", "8"),
                (8, "3", "9"),
                (9, "3", "10"),
                (10, "4", "10"),
                (11, "4", "11"),
                (13, "4", "12"),
                (15, "4", "13"),
                (17, "4", "14"),
                (19, "4", "15"),
            ),
            effects=({"target": "spellcasting", "key": "charisma", "amount": "pact_magic"},),
        ),
        SrdFeature(
            "Magical Cunning",
            2,
            "A 1 minute rite regains expended Pact Magic slots, up to half your maximum "
            "(round up). Once per Long Rest.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        SrdFeature(
            "Warlock Subclass",
            3,
            "Choose a Warlock subclass.",
            choice_kind="subclass",
            choice_count=1,
        ),
        _asi(4),
        _asi(8),
        SrdFeature(
            "Contact Patron",
            9,
            "You always have Contact Other Plane prepared. Cast it once per Long Rest "
            "without a slot, and you automatically succeed on its save.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        SrdFeature(
            "Mystic Arcanum (level 6 spell)",
            11,
            "Choose a level 6 Warlock spell. Cast it once per Long Rest without a slot. "
            "Replace it when you gain a Warlock level.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        _asi(12),
        SrdFeature(
            "Mystic Arcanum (level 7 spell)",
            13,
            "Choose a level 7 Warlock spell. Cast it once per Long Rest without a slot.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        SrdFeature(
            "Mystic Arcanum (level 8 spell)",
            15,
            "Choose a level 8 Warlock spell. Cast it once per Long Rest without a slot.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        _asi(16),
        SrdFeature(
            "Mystic Arcanum (level 9 spell)",
            17,
            "Choose a level 9 Warlock spell. Cast it once per Long Rest without a slot.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        _epic_boon("Boon of Fate"),
        SrdFeature(
            "Eldritch Master",
            20,
            "Magical Cunning regains all your expended Pact Magic spell slots.",
        ),
    ),
    subclasses=(
        SrdSubclass(
            "Fiend Patron",
            "Your pact draws on the Lower Planes, the realms of perdition.",
            features=(
                SrdFeature(
                    "Dark One's Blessing",
                    3,
                    "When you or a creature within 10 feet of you reduces an enemy to 0 Hit "
                    "Points, you gain Temporary Hit Points equal to Charisma modifier plus "
                    "Warlock level.",
                ),
                SrdFeature(
                    "Fiend Spells",
                    3,
                    "You always have certain spells prepared at Warlock levels 3, 5, 7 and 9, "
                    "such as Burning Hands, Fireball and Geas.",
                ),
                SrdFeature(
                    "Dark One's Own Luck",
                    6,
                    "Add 1d10 to an ability check or saving throw after seeing the roll. Uses "
                    "equal your Charisma modifier (minimum 1) per Long Rest.",
                    uses_kind="ability",
                    uses_ability="charisma",
                    recharge="long",
                ),
                SrdFeature(
                    "Fiendish Resilience",
                    10,
                    "After each Short or Long Rest, choose one damage type other than Force. "
                    "You have Resistance to it until you choose another.",
                ),
                SrdFeature(
                    "Hurl Through Hell",
                    14,
                    "Once per turn on a hit, send the target through the Lower Planes. It takes "
                    "8d10 Psychic damage and is Incapacitated unless it saves. Once per Long "
                    "Rest, or spend a Pact Magic slot.",
                    uses_kind="fixed",
                    uses_count=1,
                    recharge="long",
                    restore_with={"kind": "pact_slot"},
                ),
            ),
        ),
    ),
)

WIZARD = SrdClass(
    "Wizard",
    features=(
        _core(
            "Wizard",
            6,
            ("intelligence", "wisdom"),
            ("arcana", "history", "insight", "investigation", "medicine", "nature", "religion"),
            "simple weapons",
            "none",
        ),
        SrdFeature(
            "Spellcasting",
            1,
            "Cast Wizard spells using Intelligence. Keep a spellbook, prepare spells from it "
            "after each Long Rest, and add two spells each level up.",
            level_table=_table(
                ("Cantrips", "Prepared Spells"),
                (1, "3", "4"),
                (2, "3", "5"),
                (3, "3", "6"),
                (4, "4", "7"),
                (5, "4", "9"),
                (6, "4", "10"),
                (7, "4", "11"),
                (8, "4", "12"),
                (9, "4", "14"),
                (10, "5", "15"),
                (11, "5", "16"),
                (13, "5", "17"),
                (14, "5", "18"),
                (15, "5", "19"),
                (16, "5", "21"),
                (17, "5", "22"),
                (18, "5", "23"),
                (19, "5", "24"),
                (20, "5", "25"),
            ),
            effects=({"target": "spellcasting", "key": "intelligence", "amount": "full_caster"},),
        ),
        SrdFeature(
            "Ritual Adept",
            1,
            "Cast any spell with the Ritual tag from your spellbook as a Ritual, "
            "without preparing it.",
        ),
        SrdFeature(
            "Arcane Recovery",
            1,
            "After a Short Rest, recover spell slots with a combined level up to half your "
            "Wizard level (round up), none above level 5. Once per Long Rest.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        SrdFeature(
            "Scholar",
            2,
            "Choose one skill you are proficient in from the list. You gain Expertise in it.",
            choice_kind="expertise",
            choice_count=1,
            choice_from=("arcana", "history", "investigation", "medicine", "nature", "religion"),
        ),
        SrdFeature(
            "Wizard Subclass",
            3,
            "Choose a Wizard subclass.",
            choice_kind="subclass",
            choice_count=1,
        ),
        _asi(4),
        SrdFeature(
            "Memorize Spell",
            5,
            "After a Short Rest, swap one prepared level 1+ spell for another from your spellbook.",
        ),
        _asi(8),
        _asi(12),
        _asi(16),
        SrdFeature(
            "Spell Mastery",
            18,
            "Choose a level 1 and a level 2 spell in your spellbook with an action casting "
            "time. Always have them prepared and cast them at lowest level without a slot.",
        ),
        _epic_boon("Boon of Spell Recall"),
        SrdFeature(
            "Signature Spells",
            20,
            "Choose two level 3 spells in your spellbook. Always have them prepared and cast "
            "each once at level 3 per Short or Long Rest without a slot.",
            recharge="short_or_long",
        ),
    ),
    subclasses=(
        SrdSubclass(
            "Evoker",
            "Your studies focus on magic that creates powerful elemental effects.",
            features=(
                SrdFeature(
                    "Evocation Savant",
                    3,
                    "Add two Evocation Wizard spells of level 2 or lower to your spellbook "
                    "for free, and one more for each new level of spell slots.",
                ),
                SrdFeature(
                    "Potent Cantrip",
                    3,
                    "When you miss with a cantrip or its target saves, the target still "
                    "takes half the cantrip's damage but no other effect.",
                ),
                SrdFeature(
                    "Sculpt Spells",
                    6,
                    "When you cast an Evocation spell, chosen creatures (1 plus spell level) "
                    "automatically succeed on their saves and take no damage on a success.",
                ),
                SrdFeature(
                    "Empowered Evocation",
                    10,
                    "Add your Intelligence modifier to one damage roll of a Wizard Evocation "
                    "spell you cast.",
                ),
                SrdFeature(
                    "Overchannel",
                    14,
                    "Deal maximum damage with a Wizard spell of level 1-5. The first use is "
                    "free. Later uses before a Long Rest deal Necrotic damage to you.",
                ),
            ),
        ),
    ),
)

CLASSES = (SORCERER, WARLOCK, WIZARD)

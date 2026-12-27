"""SRD 5.1 (2014) data for the Barbarian, Bard and Cleric classes and their SRD subclass.

Source: System Reference Document 5.1 (SRD_CC_v5.1.pdf, from
https://media.dndbeyond.com/compendium-images/srd/5.1/SRD_CC_v5.1.pdf), pages 8-18.
Barbarian and Path of the Berserker are on pages 8-10, Bard and College of Lore on pages
11-14, Cleric and Life Domain on pages 15-18.

This work includes material taken from the System Reference Document 5.1 ("SRD 5.1") by
Wizards of the Coast LLC and available at
https://dnd.wizards.com/resources/systems-reference-document. The SRD 5.1 is licensed under
the Creative Commons Attribution 4.0 International License available at
https://creativecommons.org/licenses/by/4.0/legalcode.

The text here is a short summary of it.

Naming: a repeated feature name keeps the SRD heading the first time and gets " (level N)"
after that, because a source may not repeat a name. A table entry that only changes a number
gets no row of its own; the number stays in the text of the feature it scales. Spells and armor
training stay as text. Use counts, rests and class-table columns sit in the number fields.
"""

from character_options.srd import SrdClass, SrdFeature, SrdSubclass, raise_score
from character_options.srd.edition2014_multiclass_traits import _armor, _train

EDITION = "2014"

F = SrdFeature


def _table(columns, *rows):
    return {
        "columns": list(columns),
        "rows": [{"level": r[0], "values": list(r[1:])} for r in rows],
    }


def _proficiencies(saves, count, skills, text, effects=()):
    return F(
        "Proficiencies",
        1,
        text,
        grants_saves=saves,
        choice_kind="skill",
        choice_count=count,
        choice_from=skills,
        class_role="first",
        effects=effects,
    )


def _asi(level, name="Ability Score Improvement"):
    return F(
        name,
        level,
        "Raise one ability score by 2, or two scores by 1 (maximum 20). If your table "
        "allows feats, you can take a feat you qualify for instead.",
        choice_kind="feat",
        choice_count=1,
    )


def _subclass(name, level, text):
    return F(name, level, text, choice_kind="subclass", choice_count=1)


BARBARIAN_SKILLS = (
    "animal_handling",
    "athletics",
    "intimidation",
    "nature",
    "perception",
    "survival",
)

BARBARIAN = SrdClass(
    name="Barbarian",
    features=(
        _proficiencies(
            ("strength", "constitution"),
            2,
            BARBARIAN_SKILLS,
            "Hit Die d12. Proficient with light armor, medium armor, shields, simple weapons "
            "and martial weapons. No tool proficiencies.",
            effects=_train("simple", "martial") + _armor("light", "medium", "shield"),
        ),
        F(
            "Rage",
            1,
            "As a bonus action, rage for 1 minute. You gain advantage on Strength checks and "
            "saves, extra melee damage with Strength, and resistance to weapon damage. Not "
            "with heavy armor or spells. Uses per long rest and damage grow with level.",
            uses_kind="table",
            resource="rage",
            recharge="long",
            level_table=_table(
                ["Rages", "Rage Damage"],
                (1, "2", "+2"),
                (3, "3", "+2"),
                (6, "4", "+2"),
                (9, "4", "+3"),
                (12, "5", "+3"),
                (16, "5", "+4"),
                (17, "6", "+4"),
                (20, "Unlimited", "+4"),
            ),
        ),
        F(
            "Unarmored Defense",
            1,
            "Without armor, your AC is 10 plus your Dexterity and Constitution modifiers. You "
            "can still use a shield.",
            effects=(
                {
                    "target": "ac_base",
                    "amount": "ability_mod",
                    "ability": "constitution",
                    "value": 0,
                    "condition": "no_armor",
                },
            ),
        ),
        F(
            "Reckless Attack",
            2,
            "On your first attack of a turn, you can attack recklessly. You have advantage on "
            "Strength melee attacks this turn, and attacks against you have advantage until "
            "your next turn.",
        ),
        F(
            "Danger Sense",
            2,
            "You have advantage on Dexterity saves against effects you can see, such as traps "
            "and spells. You cannot be blinded, deafened or incapacitated.",
        ),
        _subclass(
            "Primal Path",
            3,
            "Choose a path that shapes your rage. It grants features at levels 3, 6, 10 and 14.",
        ),
        _asi(4),
        F(
            "Extra Attack",
            5,
            "You can attack twice, instead of once, when you take the Attack action.",
        ),
        F(
            "Fast Movement",
            5,
            "Your speed increases by 10 feet while you do not wear heavy armor.",
            effects=(
                {
                    "target": "speed",
                    "amount": "fixed",
                    "value": 10,
                    "condition": "no_heavy_armor",
                },
            ),
        ),
        F(
            "Feral Instinct",
            7,
            "You have advantage on initiative rolls. If surprised, you can act normally on "
            "your first turn if you rage before doing anything else.",
            effects=({"target": "initiative", "amount": "advantage"},),
        ),
        _asi(8, "Ability Score Improvement (level 8)"),
        F(
            "Brutal Critical",
            9,
            "On a melee critical hit, roll one extra weapon damage die. This becomes two "
            "dice at level 13 and three dice at level 17.",
            level_table=_table(["Brutal Critical"], (9, "1 die"), (13, "2 dice"), (17, "3 dice")),
        ),
        F(
            "Relentless Rage",
            11,
            "If you drop to 0 hit points while raging, make a DC 10 Constitution save to "
            "drop to 1 hit point instead. The DC rises by 5 per use until a rest.",
            recharge="short_or_long",
        ),
        _asi(12, "Ability Score Improvement (level 12)"),
        F(
            "Persistent Rage",
            15,
            "Your rage ends early only if you fall unconscious or choose to end it.",
        ),
        _asi(16, "Ability Score Improvement (level 16)"),
        F(
            "Indomitable Might",
            18,
            "If your total on a Strength check is below your Strength score, you can use "
            "the score instead.",
        ),
        _asi(19, "Ability Score Improvement (level 19)"),
        F(
            "Primal Champion",
            20,
            "Your Strength and Constitution scores increase by 4. Their maximum is now 24.",
            effects=(raise_score("strength", 4, 24), raise_score("constitution", 4, 24)),
        ),
    ),
    subclasses=(
        SrdSubclass(
            name="Path of the Berserker",
            description=(
                "A path of untrammeled fury. Berserkers revel in the chaos of battle and "
                "ignore their own well-being."
            ),
            features=(
                F(
                    "Frenzy",
                    3,
                    "When you rage, you can frenzy. For the rage, you can make one melee "
                    "weapon attack as a bonus action each turn. When the rage ends, you "
                    "gain one level of exhaustion.",
                ),
                F(
                    "Mindless Rage",
                    6,
                    "You cannot be charmed or frightened while raging. Entering a rage "
                    "suspends any such effect on you.",
                ),
                F(
                    "Intimidating Presence",
                    10,
                    "As an action, frighten a creature within 30 feet that can see or hear "
                    "you, unless it passes a Wisdom save. You can extend the effect on later "
                    "turns. A creature that saves is immune for 24 hours.",
                ),
                F(
                    "Retaliation",
                    14,
                    "When a creature within 5 feet of you damages you, you can use your "
                    "reaction to make a melee weapon attack against it.",
                ),
            ),
        ),
    ),
)

BARD = SrdClass(
    name="Bard",
    features=(
        _proficiencies(
            ("dexterity", "charisma"),
            3,
            (),
            "Hit Die d8. Proficient with light armor, simple weapons, hand crossbows, "
            "longswords, rapiers and shortswords. Pick three musical instruments.",
            effects=_train("simple", "hand_crossbow", "longsword", "rapier", "shortsword")
            + _armor("light"),
        ),
        F(
            "Spellcasting",
            1,
            "Cast bard spells using Charisma, with slots from the Bard table. You know a "
            "set number of cantrips and spells and can swap one spell per level. A musical "
            "instrument works as a focus. You can cast known ritual spells as rituals.",
            level_table=_table(
                ["Cantrips", "Spells Known"],
                (1, "2", "4"),
                (2, "2", "5"),
                (3, "2", "6"),
                (4, "3", "7"),
                (5, "3", "8"),
                (6, "3", "9"),
                (7, "3", "10"),
                (8, "3", "11"),
                (9, "3", "12"),
                (10, "4", "14"),
                (11, "4", "15"),
                (13, "4", "16"),
                (14, "4", "18"),
                (15, "4", "19"),
                (17, "4", "20"),
                (18, "4", "22"),
            ),
            effects=({"target": "spellcasting", "key": "charisma", "amount": "full_caster"},),
        ),
        F(
            "Bardic Inspiration",
            1,
            "As a bonus action, give a creature within 60 feet a d6 to add to one check, "
            "attack or save within 10 minutes. Uses equal your Charisma modifier per long "
            "rest. The die becomes d8, d10 and d12 at levels 5, 10 and 15.",
            uses_kind="ability",
            uses_ability="charisma",
            resource="bardic_inspiration",
            recharge="long",
            level_table=_table(
                ["Bardic Inspiration"], (1, "d6"), (5, "d8"), (10, "d10"), (15, "d12")
            ),
        ),
        F(
            "Jack of All Trades",
            2,
            "Add half your proficiency bonus, rounded down, to any ability check that does "
            "not already include it.",
            effects=({"target": "skill", "key": "all", "amount": "half_proficiency"},),
        ),
        F(
            "Song of Rest",
            2,
            "During a short rest, allies who spend Hit Dice and hear you regain an extra "
            "1d6 hit points. The die becomes d8, d10 and d12 at levels 9, 13 and 17.",
            level_table=_table(
                ["Song of Rest"], (2, "1d6"), (9, "1d8"), (13, "1d10"), (17, "1d12")
            ),
        ),
        _subclass(
            "Bard College",
            3,
            "Choose a bard college. It grants features at levels 3, 6 and 14.",
        ),
        F(
            "Expertise",
            3,
            "Pick two skill proficiencies. Your proficiency bonus is doubled on checks "
            "that use them.",
            choice_kind="expertise",
            choice_count=2,
        ),
        _asi(4),
        F(
            "Font of Inspiration",
            5,
            "You regain all expended Bardic Inspiration uses when you finish a short or long rest.",
            recharge="short_or_long",
        ),
        F(
            "Countercharm",
            6,
            "As an action, start a performance until the end of your next turn. You and "
            "friendly creatures within 30 feet who hear you have advantage on saves against "
            "being frightened or charmed.",
        ),
        _asi(8, "Ability Score Improvement (level 8)"),
        F(
            "Expertise (level 10)",
            10,
            "Pick two more skill proficiencies to gain the doubled proficiency bonus.",
            choice_kind="expertise",
            choice_count=2,
        ),
        F(
            "Magical Secrets",
            10,
            "Learn two spells from any class. Each must be a cantrip or a level you can "
            "cast. They count as bard spells for you.",
        ),
        _asi(12, "Ability Score Improvement (level 12)"),
        F(
            "Magical Secrets (level 14)",
            14,
            "Learn two more spells from any class, as for Magical Secrets.",
        ),
        _asi(16, "Ability Score Improvement (level 16)"),
        F(
            "Magical Secrets (level 18)",
            18,
            "Learn two more spells from any class, as for Magical Secrets.",
        ),
        _asi(19, "Ability Score Improvement (level 19)"),
        F(
            "Superior Inspiration",
            20,
            "When you roll initiative with no Bardic Inspiration uses left, you regain one.",
        ),
    ),
    subclasses=(
        SrdSubclass(
            name="College of Lore",
            description=(
                "Bards who collect knowledge from scholarly tomes and peasant tales alike, "
                "and use it to hold an audience spellbound."
            ),
            features=(
                F(
                    "Bonus Proficiencies",
                    3,
                    "You gain proficiency with three skills of your choice.",
                    choice_kind="skill",
                    choice_count=3,
                ),
                F(
                    "Cutting Words",
                    3,
                    "As a reaction, spend a Bardic Inspiration use to subtract the die from "
                    "an attack roll, ability check or damage roll of a creature within 60 "
                    "feet that can hear you.",
                ),
                F(
                    "Additional Magical Secrets",
                    6,
                    "Learn two spells from any class. Each must be a cantrip or a level you "
                    "can cast. They do not count against your spells known.",
                ),
                F(
                    "Peerless Skill",
                    14,
                    "When you make an ability check, you can spend a Bardic Inspiration use "
                    "and add the die to the roll.",
                ),
            ),
        ),
    ),
)

CLERIC = SrdClass(
    name="Cleric",
    features=(
        _proficiencies(
            ("wisdom", "charisma"),
            2,
            ("history", "insight", "medicine", "persuasion", "religion"),
            "Hit Die d8. Proficient with light armor, medium armor, shields and simple "
            "weapons. No tool proficiencies.",
            effects=_train("simple") + _armor("light", "medium", "shield"),
        ),
        F(
            "Spellcasting",
            1,
            "Cast cleric spells using Wisdom, with slots from the Cleric table. After a long "
            "rest, prepare Wisdom modifier plus cleric level spells. A holy symbol works as "
            "a focus. You can cast prepared ritual spells as rituals.",
            level_table=_table(["Cantrips"], (1, "3"), (4, "4"), (10, "5")),
            effects=({"target": "spellcasting", "key": "wisdom", "amount": "full_caster"},),
        ),
        _subclass(
            "Divine Domain",
            1,
            "Choose a domain tied to your deity. It grants domain spells and features at "
            "levels 1, 2, 6, 8 and 17.",
        ),
        F(
            "Channel Divinity",
            2,
            "Channel divine energy for an effect, once between rests. You get two uses at "
            "level 6 and three at level 18. Turn Undead and a domain effect come first.",
            uses_kind="table",
            resource="channel_divinity",
            recharge="short_or_long",
            level_table=_table(["Uses"], (2, "1"), (6, "2"), (18, "3")),
        ),
        F(
            "Channel Divinity: Turn Undead",
            2,
            "As an action, undead within 30 feet that see or hear you make a Wisdom save. "
            "On a fail, each is turned for 1 minute or until it takes damage.",
        ),
        _asi(4),
        F(
            "Destroy Undead",
            5,
            "An undead that fails its save against Turn Undead is destroyed if its CR is "
            "low enough: 1/2 at level 5, 1 at 8, 2 at 11, 3 at 14, 4 at 17.",
            level_table=_table(
                ["Destroys Undead of CR"],
                (5, "1/2 or lower"),
                (8, "1 or lower"),
                (11, "2 or lower"),
                (14, "3 or lower"),
                (17, "4 or lower"),
            ),
        ),
        _asi(8, "Ability Score Improvement (level 8)"),
        F(
            "Divine Intervention",
            10,
            "As an action, ask your deity for aid. You succeed if a d100 roll is at most "
            "your cleric level. On success, you cannot use it for 7 days.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        _asi(12, "Ability Score Improvement (level 12)"),
        _asi(16, "Ability Score Improvement (level 16)"),
        _asi(19, "Ability Score Improvement (level 19)"),
        F(
            "Divine Intervention Improvement",
            20,
            "Your call for Divine Intervention succeeds automatically, with no roll.",
        ),
    ),
    subclasses=(
        SrdSubclass(
            name="Life Domain",
            description=(
                "The domain of vibrant positive energy that sustains life. Its clerics heal "
                "the wounded and drive away death and undeath."
            ),
            features=(
                F(
                    "Life Domain Spells",
                    1,
                    "You always have these prepared. Level 1: bless, cure wounds. Level 3: "
                    "lesser restoration, spiritual weapon. Level 5: beacon of hope, "
                    "revivify. Level 7: death ward, guardian of faith. Level 9: mass cure "
                    "wounds, raise dead.",
                ),
                F(
                    "Bonus Proficiency",
                    1,
                    "You gain proficiency with heavy armor.",
                    effects=_armor("heavy"),
                ),
                F(
                    "Disciple of Life",
                    1,
                    "When a spell of level 1 or higher restores hit points to a creature, "
                    "it regains extra hit points equal to 2 plus the spell's level.",
                ),
                F(
                    "Channel Divinity: Preserve Life",
                    2,
                    "As an action, heal creatures within 30 feet, dividing hit points equal "
                    "to five times your cleric level. This cannot raise a creature above "
                    "half its maximum. Not for undead or constructs.",
                ),
                F(
                    "Blessed Healer",
                    6,
                    "When you cast a healing spell of level 1 or higher on another "
                    "creature, you regain hit points equal to 2 plus the spell's level.",
                ),
                F(
                    "Divine Strike",
                    8,
                    "Once per turn, when you hit with a weapon attack, deal an extra 1d8 "
                    "radiant damage. This becomes 2d8 at level 14.",
                    level_table=_table(["Divine Strike"], (8, "1d8"), (14, "2d8")),
                ),
                F(
                    "Supreme Healing",
                    17,
                    "When you would roll dice to restore hit points with a spell, use the "
                    "highest number on each die instead.",
                ),
            ),
        ),
    ),
)

CLASSES = (BARBARIAN, BARD, CLERIC)

"""SRD 5.1 (2014 rules) data for the Paladin, Ranger and Rogue classes and their SRD subclass.

Source: System Reference Document 5.1 (SRD_CC_v5.1.pdf, from
https://www.dndbeyond.com/srd), pages 30-41. Paladin and Oath of Devotion are on pages 30-33,
Ranger and Hunter on pages 35-38, Rogue and Thief on pages 39-41.
Licence: Creative Commons Attribution 4.0 International (CC-BY-4.0).
Wizards of the Coast LLC owns the SRD. The text here is a short summary of it.

Naming: a repeated feature name keeps the SRD heading the first time and gets " (level N)"
after that, because a source may not repeat a name. Subclass features of a class table belong
to the subclass, not the class. Spell lists stay as text. Uses, rests and class-table columns
fill the number fields.
There is no Epic Boon in these rules: level 19 is an Ability Score Improvement.
"""

from character_options.srd import SrdClass, SrdFeature, SrdOption, SrdSubclass
from character_options.srd.edition2014_classes_druid_fighter_monk import FIGHTING_STYLE_TEXT
from character_options.srd.edition2014_multiclass_traits import _armor, _train

EDITION = "2014"

F = SrdFeature


def _table(columns, *rows):
    return {
        "columns": list(columns),
        "rows": [{"level": r[0], "values": list(r[1:])} for r in rows],
    }


def _prof(saves, count, skills, text, effects=()):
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
        "Raise one score by 2 or two scores by 1 (maximum 20), or take a feat if your table "
        "uses feats.",
        choice_kind="feat",
        choice_count=1,
    )


def _subclass(name, cls_word):
    return F(
        name,
        3,
        f"Pick a {cls_word} subclass. It grants features at certain {cls_word} levels.",
        choice_kind="subclass",
        choice_count=1,
    )


def _style(text, options):
    return F(
        "Fighting Style",
        2,
        text,
        choice_kind="option",
        choice_count=1,
        options=tuple(
            SrdOption(n, d, effects=e[0] if e else (), **FIGHTING_STYLE_TEXT.get(n, {}))
            for n, d, *e in options
        ),
    )


_DEFENSE = (
    "Defense",
    "While you wear armor, gain a +1 bonus to AC.",
    ({"target": "ac", "amount": "fixed", "value": 1, "condition": "armor"},),
)
_DUELING = (
    "Dueling",
    "Wielding a melee weapon in one hand and no other weapons, gain +2 to its damage rolls.",
)

FAVORED_ENEMIES = (
    "Aberrations",
    "Beasts",
    "Celestials",
    "Constructs",
    "Dragons",
    "Elementals",
    "Fey",
    "Fiends",
    "Giants",
    "Monstrosities",
    "Oozes",
    "Plants",
    "Undead",
    "Two humanoid races",
)
TERRAINS = ("Arctic", "Coast", "Desert", "Forest", "Grassland", "Mountain", "Swamp")


def _enemy(name, level, text):
    return F(
        name,
        level,
        text,
        choice_kind="option",
        choice_count=1,
        options=tuple(SrdOption(n) for n in FAVORED_ENEMIES),
    )


def _terrain(name, level, text):
    return F(
        name,
        level,
        text,
        choice_kind="option",
        choice_count=1,
        options=tuple(SrdOption(n) for n in TERRAINS),
    )


PALADIN = SrdClass(
    name="Paladin",
    features=(
        _prof(
            ("wisdom", "charisma"),
            2,
            ("athletics", "insight", "intimidation", "medicine", "persuasion", "religion"),
            "Hit die d10. Proficient with all armor, shields, and Simple and Martial weapons. "
            "No tool proficiencies.",
            effects=_train("simple", "martial") + _armor("light", "medium", "heavy", "shield"),
        ),
        F(
            "Divine Sense",
            1,
            "As an action, know the location of celestials, fiends and undead within 60 feet "
            "until the end of your next turn. Uses equal 1 + Charisma modifier per Long Rest.",
            recharge="long",
        ),
        F(
            "Lay on Hands",
            1,
            "A healing pool of five times your Paladin level, refilled on a Long Rest. As an "
            "action, touch a creature to restore Hit Points, or spend 5 to cure a disease or "
            "poison. No effect on undead and constructs.",
            recharge="long",
        ),
        _style(
            "Adopt a style of fighting as your specialty. You cannot take a style twice.",
            (
                _DEFENSE,
                _DUELING,
                (
                    "Great Weapon Fighting",
                    "Reroll a 1 or 2 on a damage die with a two-handed or versatile melee "
                    "weapon you wield with two hands.",
                ),
                (
                    "Protection",
                    "While wielding a shield, use your reaction to impose disadvantage on an "
                    "attack against an ally within 5 feet of you.",
                ),
            ),
        ),
        F(
            "Spellcasting",
            2,
            "You prepare Paladin spells, a number equal to your Charisma modifier plus half "
            "your Paladin level, and cast them with spell slots. Charisma is your "
            "spellcasting ability and a holy symbol is your focus.",
            effects=({"target": "spellcasting", "key": "charisma", "amount": "half_caster"},),
        ),
        F(
            "Divine Smite",
            2,
            "When you hit with a melee weapon attack, spend a spell slot to deal extra "
            "radiant damage: 2d8 for a 1st-level slot, +1d8 per higher level, up to 5d8. "
            "Add 1d8 against undead and fiends.",
        ),
        F(
            "Divine Health",
            3,
            "The divine magic in you makes you immune to disease.",
        ),
        _subclass("Sacred Oath", "Paladin"),
        _asi(4),
        F(
            "Extra Attack",
            5,
            "You can attack twice when you take the Attack action.",
        ),
        F(
            "Aura of Protection",
            6,
            "You and friendly creatures within 10 feet add your Charisma modifier (minimum "
            "+1) to saving throws while you are conscious.",
            level_table=_table(
                ["Aura range"],
                (6, "10 feet"),
                (18, "30 feet"),
            ),
        ),
        _asi(8, "Ability Score Improvement (level 8)"),
        F(
            "Aura of Courage",
            10,
            "You and friendly creatures within 10 feet cannot be frightened while you are "
            "conscious.",
            level_table=_table(
                ["Aura range"],
                (10, "10 feet"),
                (18, "30 feet"),
            ),
        ),
        F(
            "Improved Divine Smite",
            11,
            "All your melee weapon hits deal an extra 1d8 radiant damage. This adds to Divine "
            "Smite.",
        ),
        _asi(12, "Ability Score Improvement (level 12)"),
        F(
            "Cleansing Touch",
            14,
            "As an action, end one spell on yourself or a willing creature you touch. Use it "
            "a number of times equal to your Charisma modifier (minimum once) per Long Rest.",
            uses_kind="ability",
            uses_ability="charisma",
            recharge="long",
        ),
        _asi(16, "Ability Score Improvement (level 16)"),
        F(
            "Aura Improvements",
            18,
            "The range of your Aura of Protection, Aura of Courage and oath auras grows to "
            "30 feet.",
        ),
        _asi(19, "Ability Score Improvement (level 19)"),
    ),
    subclasses=(
        SrdSubclass(
            name="Oath of Devotion",
            description=(
                "The loftiest ideals of justice, virtue and order. These paladins are knights "
                "in shining armor who act with honor and protect the greater good."
            ),
            features=(
                F(
                    "Tenets of Devotion",
                    3,
                    "Honesty, Courage, Compassion, Honor and Duty: do not lie, do not fear to "
                    "act, protect the weak, set a fair example and obey just authority.",
                ),
                F(
                    "Oath Spells",
                    3,
                    "Always-prepared spells at Paladin levels 3, 5, 9, 13 and 17: protection "
                    "from evil and good and sanctuary; lesser restoration and zone of truth; "
                    "beacon of hope and dispel magic; freedom of movement and guardian of "
                    "faith; commune and flame strike.",
                ),
                F(
                    "Channel Divinity",
                    3,
                    "Two options, one use per Short or Long Rest. Sacred Weapon: for 1 minute "
                    "add your Charisma modifier to attacks with a weapon that sheds light. "
                    "Turn the Unholy: fiends and undead within 30 feet make a Wisdom save or "
                    "are turned.",
                    uses_kind="fixed",
                    uses_count=1,
                    resource="channel_divinity",
                    recharge="short_or_long",
                ),
                F(
                    "Aura of Devotion",
                    7,
                    "You and friendly creatures within 10 feet cannot be charmed while you "
                    "are conscious.",
                    level_table=_table(
                        ["Aura range"],
                        (7, "10 feet"),
                        (18, "30 feet"),
                    ),
                ),
                F(
                    "Purity of Spirit",
                    15,
                    "You are always under the effects of protection from evil and good.",
                ),
                F(
                    "Holy Nimbus",
                    20,
                    "As an action, shed sunlight for 1 minute. Enemies that start their turn "
                    "in the bright light take 10 radiant damage. You have advantage on saves "
                    "against spells from fiends and undead. Once per Long Rest.",
                    uses_kind="fixed",
                    uses_count=1,
                    recharge="long",
                ),
            ),
        ),
    ),
)

RANGER = SrdClass(
    name="Ranger",
    features=(
        _prof(
            ("strength", "dexterity"),
            3,
            (
                "animal_handling",
                "athletics",
                "insight",
                "investigation",
                "nature",
                "perception",
                "stealth",
                "survival",
            ),
            "Hit die d10. Proficient with light and medium armor, shields, and Simple and "
            "Martial weapons. No tool proficiencies.",
            effects=_train("simple", "martial") + _armor("light", "medium", "shield"),
        ),
        _enemy(
            "Favored Enemy",
            1,
            "Pick a type of favored enemy, or two humanoid races. Gain advantage on Survival "
            "checks to track them and Intelligence checks to recall facts about them, and "
            "learn one of their languages.",
        ),
        _terrain(
            "Natural Explorer",
            1,
            "Pick a favored terrain. Your proficiency bonus doubles on Intelligence and "
            "Wisdom checks about it. Travel there is easier and safer for your group.",
        ),
        _style(
            "Adopt a style of fighting as your specialty. You cannot take a style twice.",
            (
                (
                    "Archery",
                    "Gain a +2 bonus to attack rolls with ranged weapons.",
                    ({"target": "attack", "key": "ranged", "amount": "fixed", "value": 2},),
                ),
                _DEFENSE,
                _DUELING,
                (
                    "Two-Weapon Fighting",
                    "When you fight with two weapons, add your ability modifier to the damage "
                    "of the second attack.",
                ),
            ),
        ),
        F(
            "Spellcasting",
            2,
            "You know a number of Ranger spells that grows with level and cast them with "
            "spell slots. Wisdom is your spellcasting ability.",
            level_table=_table(
                ["Spells Known"],
                (2, "2"),
                (3, "3"),
                (5, "4"),
                (7, "5"),
                (9, "6"),
                (11, "7"),
                (13, "8"),
                (15, "9"),
                (17, "10"),
                (19, "11"),
            ),
            effects=({"target": "spellcasting", "key": "wisdom", "amount": "half_caster"},),
        ),
        _subclass("Ranger Archetype", "Ranger"),
        F(
            "Primeval Awareness",
            3,
            "Spend a ranger spell slot to sense aberrations, celestials, dragons, elementals, "
            "fey, fiends and undead within 1 mile (6 miles in favored terrain) for 1 minute "
            "per slot level.",
        ),
        _asi(4),
        F(
            "Extra Attack",
            5,
            "You can attack twice when you take the Attack action.",
        ),
        _enemy(
            "Favored Enemy (level 6)",
            6,
            "Pick an additional favored enemy and learn one of their languages.",
        ),
        _terrain(
            "Natural Explorer (level 6)",
            6,
            "Pick an additional favored terrain.",
        ),
        _asi(8, "Ability Score Improvement (level 8)"),
        F(
            "Land's Stride",
            8,
            "Nonmagical difficult terrain costs you no extra movement, and nonmagical plants "
            "do not slow or hurt you. You have advantage on saves against plants magically "
            "made to impede movement.",
        ),
        _terrain(
            "Natural Explorer (level 10)",
            10,
            "Pick an additional favored terrain.",
        ),
        F(
            "Hide in Plain Sight",
            10,
            "After 1 minute of making camouflage, gain +10 to Stealth checks while you stay "
            "still against a solid surface.",
        ),
        _asi(12, "Ability Score Improvement (level 12)"),
        _enemy(
            "Favored Enemy (level 14)",
            14,
            "Pick an additional favored enemy and learn one of their languages.",
        ),
        F(
            "Vanish",
            14,
            "You can Hide as a bonus action. Nonmagical means cannot track you unless you "
            "leave a trail.",
        ),
        _asi(16, "Ability Score Improvement (level 16)"),
        F(
            "Feral Senses",
            18,
            "Attacking a creature you cannot see does not give disadvantage. You know where "
            "invisible creatures within 30 feet are, unless they are hidden.",
        ),
        _asi(19, "Ability Score Improvement (level 19)"),
        F(
            "Foe Slayer",
            20,
            "Once per turn, add your Wisdom modifier to the attack or damage roll against a "
            "favored enemy.",
        ),
    ),
    subclasses=(
        SrdSubclass(
            name="Hunter",
            description=(
                "A bulwark between civilization and the terrors of the wilderness. Hunters "
                "learn special techniques against ogres, orc hordes, giants and dragons."
            ),
            features=(
                F(
                    "Hunter's Prey",
                    3,
                    "Gain one of these features.",
                    choice_kind="option",
                    choice_count=1,
                    options=(
                        SrdOption(
                            "Colossus Slayer",
                            "Once per turn, a weapon hit deals an extra 1d8 damage to a "
                            "creature below its hit point maximum.",
                        ),
                        SrdOption(
                            "Giant Killer",
                            "When a Large or larger creature within 5 feet attacks you, use "
                            "your reaction to attack it.",
                        ),
                        SrdOption(
                            "Horde Breaker",
                            "Once per turn, make an extra attack with the same weapon "
                            "against another creature within 5 feet of the target.",
                        ),
                    ),
                ),
                F(
                    "Defensive Tactics",
                    7,
                    "Gain one of these features.",
                    choice_kind="option",
                    choice_count=1,
                    options=(
                        SrdOption(
                            "Escape the Horde",
                            "Opportunity attacks against you have disadvantage.",
                        ),
                        SrdOption(
                            "Multiattack Defense",
                            "After a creature hits you, gain +4 AC against its later attacks "
                            "that turn.",
                        ),
                        SrdOption(
                            "Steel Will",
                            "Gain advantage on saving throws against being frightened.",
                        ),
                    ),
                ),
                F(
                    "Multiattack",
                    11,
                    "Gain one of these features.",
                    choice_kind="option",
                    choice_count=1,
                    options=(
                        SrdOption(
                            "Volley",
                            "As an action, make a ranged attack against each creature within "
                            "10 feet of a point you can see in range.",
                        ),
                        SrdOption(
                            "Whirlwind Attack",
                            "As an action, make a melee attack against each creature within "
                            "5 feet of you.",
                        ),
                    ),
                ),
                F(
                    "Superior Hunter's Defense",
                    15,
                    "Gain one of these features.",
                    choice_kind="option",
                    choice_count=1,
                    options=(
                        SrdOption(
                            "Evasion",
                            "On a successful Dexterity save for half damage, take none; on a "
                            "failure, take half.",
                        ),
                        SrdOption(
                            "Stand Against the Tide",
                            "When a creature misses you in melee, use your reaction to make "
                            "it repeat the attack against another creature.",
                        ),
                        SrdOption(
                            "Uncanny Dodge",
                            "Use your reaction to halve damage from an attacker you can see.",
                        ),
                    ),
                ),
            ),
        ),
    ),
)

ROGUE = SrdClass(
    name="Rogue",
    features=(
        _prof(
            ("dexterity", "intelligence"),
            4,
            (
                "acrobatics",
                "athletics",
                "deception",
                "insight",
                "intimidation",
                "investigation",
                "perception",
                "performance",
                "persuasion",
                "sleight_of_hand",
                "stealth",
            ),
            "Hit die d8. Proficient with light armor, Simple weapons, hand crossbows, "
            "longswords, rapiers and shortswords, and thieves' tools.",
            effects=_train("simple", "hand_crossbow", "longsword", "rapier", "shortsword")
            + _armor("light"),
        ),
        F(
            "Expertise",
            1,
            "Double your proficiency bonus for two skills you are proficient in, or one skill "
            "and thieves' tools. Pick two more at Rogue level 6.",
            choice_kind="expertise",
            choice_count=2,
        ),
        F(
            "Sneak Attack",
            1,
            "Once per turn, deal extra damage with a finesse or ranged weapon if you have "
            "advantage, or an enemy of the target is within 5 feet of it. The dice grow with "
            "level, from 1d6 to 10d6.",
            level_table=_table(
                ["Sneak Attack"],
                (1, "1d6"),
                (3, "2d6"),
                (5, "3d6"),
                (7, "4d6"),
                (9, "5d6"),
                (11, "6d6"),
                (13, "7d6"),
                (15, "8d6"),
                (17, "9d6"),
                (19, "10d6"),
            ),
        ),
        F(
            "Thieves' Cant",
            1,
            "You know a secret mix of dialect and code, and secret signs, that only other "
            "rogues understand.",
        ),
        F(
            "Cunning Action",
            2,
            "Use a bonus action each turn to Dash, Disengage or Hide.",
        ),
        _subclass("Roguish Archetype", "Rogue"),
        _asi(4),
        F(
            "Uncanny Dodge",
            5,
            "Use your reaction to halve damage from an attacker you can see.",
        ),
        F(
            "Expertise (level 6)",
            6,
            "Pick two more proficiencies, skills or thieves' tools, to double your "
            "proficiency bonus.",
            choice_kind="expertise",
            choice_count=2,
        ),
        F(
            "Evasion",
            7,
            "On a successful Dexterity save for half damage, take none; on a failure, take half.",
        ),
        _asi(8, "Ability Score Improvement (level 8)"),
        _asi(10, "Ability Score Improvement (level 10)"),
        F(
            "Reliable Talent",
            11,
            "On an ability check that adds your proficiency bonus, treat a d20 roll of 9 or "
            "lower as a 10.",
        ),
        _asi(12, "Ability Score Improvement (level 12)"),
        F(
            "Blindsense",
            14,
            "If you can hear, you know where hidden or invisible creatures within 10 feet are.",
        ),
        F(
            "Slippery Mind",
            15,
            "Gain proficiency in Wisdom saving throws.",
            grants_saves=("wisdom",),
        ),
        _asi(16, "Ability Score Improvement (level 16)"),
        F(
            "Elusive",
            18,
            "No attack roll has advantage against you while you are not incapacitated.",
        ),
        _asi(19, "Ability Score Improvement (level 19)"),
        F(
            "Stroke of Luck",
            20,
            "Turn a missed attack into a hit, or a failed ability check into a 20. Once per "
            "Short or Long Rest.",
            uses_kind="fixed",
            uses_count=1,
            recharge="short_or_long",
        ),
    ),
    subclasses=(
        SrdSubclass(
            name="Thief",
            description=(
                "Burglars, bandits, treasure seekers and delvers. Thieves hone agility and "
                "stealth and learn to use magic items they normally could not."
            ),
            features=(
                F(
                    "Fast Hands",
                    3,
                    "Use your Cunning Action bonus action for Sleight of Hand checks, "
                    "thieves' tools on a trap or lock, or the Use an Object action.",
                ),
                F(
                    "Second-Story Work",
                    3,
                    "Climbing costs no extra movement, and running jumps go farther by your "
                    "Dexterity modifier in feet.",
                ),
                F(
                    "Supreme Sneak",
                    9,
                    "Gain advantage on Stealth checks if you move no more than half your "
                    "speed that turn.",
                ),
                F(
                    "Use Magic Device",
                    13,
                    "Ignore class, race and level requirements on magic items.",
                ),
                F(
                    "Thief's Reflexes",
                    17,
                    "Take two turns in the first round of combat, the second at initiative "
                    "minus 10. Not while surprised.",
                ),
            ),
        ),
    ),
)

CLASSES = (PALADIN, RANGER, ROGUE)

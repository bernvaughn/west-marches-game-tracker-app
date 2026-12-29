"""SRD 5.2.1 data for the Paladin, Ranger and Rogue classes and their SRD subclass.

Source: System Reference Document 5.2.1 (SRD_CC_v5.2.1.pdf, from
https://www.dndbeyond.com/srd), pages 53-64. Paladin and Oath of Devotion are on pages 53-57,
Ranger and Hunter on pages 57-61, Rogue and Thief on pages 61-64.
Licence: Creative Commons Attribution 4.0 International (CC-BY-4.0).
Wizards of the Coast LLC owns the SRD. The text here is a short summary of it.

Naming: a repeated feature name keeps the SRD heading the first time and gets " (level N)"
after that, because a source may not repeat a name. "Subclass feature" rows of a class table
belong to the subclass, not the class. Uses, rests and class-table columns are fields. Weapon
training, spell lists and other scaling numbers stay as text.
"""

from character_options.srd import SrdClass, SrdFeature, SrdOption, SrdSubclass

F = SrdFeature


def _armor(*keys):
    return tuple({"target": "armor_training", "key": key, "amount": "proficient"} for key in keys)


def _train(*keys):
    return tuple({"target": "weapon_training", "key": key, "amount": "proficient"} for key in keys)


_ARMOR = {
    "Paladin": ("light", "medium", "heavy", "shield"),
    "Ranger": ("light", "medium", "shield"),
    "Rogue": ("light",),
}
_TRAINING = {
    "Paladin": ("simple", "martial"),
    "Ranger": ("simple", "martial"),
    "Rogue": ("simple", "martial_finesse_or_light"),
}


def _table(columns, *rows):
    return {
        "columns": list(columns),
        "rows": [{"level": r[0], "values": list(r[1:])} for r in rows],
    }


def _core(cls, saves, count, skills, text):
    return F(
        f"Core {cls} Traits",
        1,
        text,
        grants_saves=saves,
        choice_kind="skill",
        choice_count=count,
        choice_from=skills,
        class_role="first",
        effects=_train(*_TRAINING[cls]) + _armor(*_ARMOR[cls]),
    )


def _asi(level, name="Ability Score Improvement"):
    return F(
        name,
        level,
        "Gain the Ability Score Improvement feat or another feat you qualify for.",
        choice_kind="feat",
        choice_count=1,
    )


def _boon(recommended_pick):
    return F(
        "Epic Boon",
        19,
        "Gain an Epic Boon feat or another feat you qualify for.",
        choice_kind="feat",
        choice_count=1,
        choice_from=("epic_boon",),
        recommended_pick=recommended_pick,
    )


def _subclass(cls):
    return F(
        f"{cls} Subclass",
        3,
        f"Pick a {cls} subclass. It grants features at certain {cls} levels.",
        choice_kind="subclass",
        choice_count=1,
    )


def _style(text):
    return F(
        "Fighting Style",
        2,
        text,
        choice_kind="feat",
        choice_count=1,
        choice_from=("fighting_style",),
    )


PALADIN = SrdClass(
    name="Paladin",
    features=(
        _core(
            "Paladin",
            ("wisdom", "charisma"),
            2,
            ("athletics", "insight", "intimidation", "medicine", "persuasion", "religion"),
            "D10 Hit Die. Proficient with Simple and Martial weapons, Light, Medium and Heavy "
            "armor, and Shields. Primary abilities are Strength and Charisma.",
        ),
        F(
            "Lay On Hands",
            1,
            "A healing pool of five times your Paladin level, refilled on a Long Rest. As a "
            "Bonus Action, touch a creature to restore Hit Points, or spend 5 to end Poisoned.",
            recharge="long",
        ),
        F(
            "Spellcasting",
            1,
            "You prepare Paladin spells and cast them with spell slots. Charisma is your "
            "spellcasting ability, and a Holy Symbol is your focus.",
            level_table=_table(
                ("Prepared Spells",),
                (1, "2"),
                (2, "3"),
                (3, "4"),
                (4, "5"),
                (5, "6"),
                (7, "7"),
                (9, "9"),
                (11, "10"),
                (13, "11"),
                (15, "12"),
                (17, "14"),
                (19, "15"),
            ),
            effects=({"target": "spellcasting", "key": "charisma", "amount": "half_caster"},),
        ),
        F(
            "Weapon Mastery",
            1,
            "Use the mastery properties of two kinds of weapons you are proficient with. You "
            "can change them after a Long Rest.",
            choice_kind="mastery",
            choice_count=2,
            choice_count_kind="fixed",
            choice_from=(),
        ),
        _style(
            "Gain a Fighting Style feat. Instead, you can take Blessed Warrior: learn two "
            "Cleric cantrips that count as Paladin spells."
        ),
        F(
            "Paladin's Smite",
            2,
            "You always have Divine Smite prepared. You can cast it once per Long Rest "
            "without a spell slot.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        F(
            "Channel Divinity",
            3,
            "Use Channel Divinity twice, regaining one use on a Short Rest and all on a Long "
            "Rest. Divine Sense detects Celestials, Fiends and Undead within 60 feet.",
            uses_kind="table",
            resource="channel_divinity",
            recharge="short_one",
            level_table=_table(
                ("Channel Divinity",),
                (3, "2"),
                (11, "3"),
            ),
        ),
        _subclass("Paladin"),
        _asi(4),
        F(
            "Extra Attack",
            5,
            "You can attack twice when you take the Attack action.",
        ),
        F(
            "Faithful Steed",
            5,
            "You always have Find Steed prepared and can cast it once per Long Rest without a "
            "spell slot.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        F(
            "Aura of Protection",
            6,
            "You and allies in a 10-foot Emanation gain a bonus to saving throws equal to "
            "your Charisma modifier (minimum +1).",
        ),
        _asi(8, "Ability Score Improvement (level 8)"),
        F(
            "Abjure Foes",
            9,
            "Spend a Channel Divinity use to frighten creatures within 60 feet. Targets "
            "equal your Charisma modifier and make a Wisdom save.",
        ),
        F(
            "Aura of Courage",
            10,
            "You and allies in your Aura of Protection are immune to the Frightened condition.",
        ),
        F(
            "Radiant Strikes",
            11,
            "Your Melee weapon and Unarmed Strike hits deal an extra 1d8 Radiant damage.",
        ),
        _asi(12, "Ability Score Improvement (level 12)"),
        F(
            "Restoring Touch",
            14,
            "When you use Lay On Hands, spend 5 pool points per condition to also remove "
            "Blinded, Charmed, Deafened, Frightened, Paralyzed or Stunned.",
        ),
        _asi(16, "Ability Score Improvement (level 16)"),
        F(
            "Aura Expansion",
            18,
            "Your Aura of Protection is now a 30-foot Emanation.",
        ),
        _boon("Boon of Truesight"),
    ),
    subclasses=(
        SrdSubclass(
            name="Oath of Devotion",
            description=(
                "Paladins bound to justice and order, like the knight in shining armor. They "
                "keep their word, protect the weak and set an honorable example."
            ),
            features=(
                F(
                    "Oath of Devotion Spells",
                    3,
                    "You always have certain spells prepared at Paladin levels 3, 5, 9, 13 and "
                    "17, such as Shield of Faith, Aid, Beacon of Hope and Commune.",
                ),
                F(
                    "Sacred Weapon",
                    3,
                    "Spend a Channel Divinity use to imbue a Melee weapon for 10 minutes. It "
                    "adds your Charisma modifier to attacks and sheds light.",
                ),
                F(
                    "Aura of Devotion",
                    7,
                    "You and allies in your Aura of Protection are immune to the Charmed "
                    "condition.",
                ),
                F(
                    "Smite of Protection",
                    15,
                    "When you cast Divine Smite, you and allies in your aura have Half Cover "
                    "until the start of your next turn.",
                ),
                F(
                    "Holy Nimbus",
                    20,
                    "As a Bonus Action, fill your aura with sunlight for 10 minutes. Enemies "
                    "starting there take Radiant damage. You have Advantage on saves forced by "
                    "Fiends and Undead. Once per Long Rest, or spend a level 5 spell slot.",
                    uses_kind="fixed",
                    uses_count=1,
                    recharge="long",
                    restore_with={"kind": "spell_slot", "min_level": 5},
                ),
            ),
        ),
    ),
)

RANGER = SrdClass(
    name="Ranger",
    features=(
        _core(
            "Ranger",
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
            "D10 Hit Die. Proficient with Simple and Martial weapons, Light and Medium armor, "
            "and Shields. Primary abilities are Dexterity and Wisdom.",
        ),
        F(
            "Spellcasting",
            1,
            "You prepare Ranger spells and cast them with spell slots. Wisdom is your "
            "spellcasting ability, and a Druidic Focus is your focus.",
            level_table=_table(
                ("Prepared Spells",),
                (1, "2"),
                (2, "3"),
                (3, "4"),
                (4, "5"),
                (5, "6"),
                (7, "7"),
                (9, "9"),
                (11, "10"),
                (13, "11"),
                (15, "12"),
                (17, "14"),
                (19, "15"),
            ),
            effects=({"target": "spellcasting", "key": "wisdom", "amount": "half_caster"},),
        ),
        F(
            "Favored Enemy",
            1,
            "You always have Hunter's Mark prepared. You can cast it without a spell slot a "
            "number of times that grows with level, regaining uses on a Long Rest.",
            recharge="long",
            level_table=_table(
                ("Favored Enemy",),
                (1, "2"),
                (5, "3"),
                (9, "4"),
                (13, "5"),
                (17, "6"),
            ),
        ),
        F(
            "Weapon Mastery",
            1,
            "Use the mastery properties of two kinds of weapons you are proficient with. You "
            "can change them after a Long Rest.",
            choice_kind="mastery",
            choice_count=2,
            choice_count_kind="fixed",
            choice_from=(),
        ),
        F(
            "Deft Explorer",
            2,
            "Gain Expertise in one skill you are proficient in, and learn two languages of "
            "your choice.",
            choice_kind="expertise",
            choice_count=1,
        ),
        _style(
            "Gain a Fighting Style feat. Instead, you can take Druidic Warrior: learn two "
            "Druid cantrips that count as Ranger spells."
        ),
        _subclass("Ranger"),
        _asi(4),
        F(
            "Extra Attack",
            5,
            "You can attack twice when you take the Attack action.",
        ),
        F(
            "Roving",
            6,
            "Your Speed rises by 10 feet without Heavy armor. You gain a Climb Speed and a "
            "Swim Speed equal to your Speed.",
            effects=(
                {
                    "target": "speed",
                    "amount": "fixed",
                    "value": 10,
                    "condition": "no_heavy_armor",
                },
            ),
        ),
        _asi(8, "Ability Score Improvement (level 8)"),
        F(
            "Expertise",
            9,
            "Gain Expertise in two more skills you are proficient in.",
            choice_kind="expertise",
            choice_count=2,
        ),
        F(
            "Tireless",
            10,
            "As a Magic action, gain 1d8 plus Wisdom modifier Temporary Hit Points, a Wisdom "
            "modifier number of times per Long Rest. A Short Rest lowers Exhaustion by 1.",
            uses_kind="ability",
            uses_ability="wisdom",
            recharge="long",
        ),
        _asi(12, "Ability Score Improvement (level 12)"),
        F(
            "Relentless Hunter",
            13,
            "Taking damage can't break your Concentration on Hunter's Mark.",
        ),
        F(
            "Nature's Veil",
            14,
            "As a Bonus Action, become Invisible until the end of your next turn. Use it a "
            "Wisdom modifier number of times per Long Rest.",
            uses_kind="ability",
            uses_ability="wisdom",
            recharge="long",
        ),
        _asi(16, "Ability Score Improvement (level 16)"),
        F(
            "Precise Hunter",
            17,
            "You have Advantage on attack rolls against the creature marked by your Hunter's Mark.",
        ),
        F(
            "Feral Senses",
            18,
            "You gain Blindsight with a range of 30 feet.",
        ),
        _boon("Boon of Dimensional Travel"),
        F(
            "Foe Slayer",
            20,
            "The damage die of your Hunter's Mark is a d10 instead of a d6.",
        ),
    ),
    subclasses=(
        SrdSubclass(
            name="Hunter",
            description=(
                "Rangers who stalk prey in the wilds and elsewhere. They protect nature and "
                "people from forces that would destroy them."
            ),
            features=(
                F(
                    "Hunter's Lore",
                    3,
                    "While a creature is marked by your Hunter's Mark, you know its "
                    "Immunities, Resistances and Vulnerabilities.",
                ),
                F(
                    "Hunter's Prey",
                    3,
                    "Pick Colossus Slayer or Horde Breaker. You can swap the choice after a "
                    "Short or Long Rest.",
                    choice_kind="option",
                    choice_count=1,
                    options=(
                        SrdOption(
                            "Colossus Slayer",
                            "A weapon hit deals an extra 1d8 damage to a creature missing "
                            "Hit Points, once per turn.",
                        ),
                        SrdOption(
                            "Horde Breaker",
                            "Once per turn, make another attack with the same weapon against "
                            "a different creature within 5 feet of the first.",
                        ),
                    ),
                ),
                F(
                    "Defensive Tactics",
                    7,
                    "Pick Escape the Horde or Multiattack Defense. You can swap the choice "
                    "after a Short or Long Rest.",
                    choice_kind="option",
                    choice_count=1,
                    options=(
                        SrdOption(
                            "Escape the Horde",
                            "Opportunity Attacks have Disadvantage against you.",
                        ),
                        SrdOption(
                            "Multiattack Defense",
                            "A creature that hits you has Disadvantage on its other attack "
                            "rolls against you this turn.",
                        ),
                    ),
                ),
                F(
                    "Superior Hunter's Prey",
                    11,
                    "Once per turn, when you damage a creature marked by Hunter's Mark, also "
                    "deal the spell's extra damage to another creature within 30 feet of it.",
                ),
                F(
                    "Superior Hunter's Defense",
                    15,
                    "When you take damage, use a Reaction to gain Resistance to it and to "
                    "other damage of the same type until the end of the turn.",
                ),
            ),
        ),
    ),
)

ROGUE = SrdClass(
    name="Rogue",
    features=(
        _core(
            "Rogue",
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
                "persuasion",
                "sleight_of_hand",
                "stealth",
            ),
            "D8 Hit Die. Proficient with Simple weapons, Martial weapons with Finesse or Light, "
            "Thieves' Tools and Light armor. Primary ability is Dexterity.",
        ),
        F(
            "Expertise",
            1,
            "Gain Expertise in two skills you are proficient in. You gain two more at "
            "Rogue level 6.",
            choice_kind="expertise",
            choice_count=2,
        ),
        F(
            "Sneak Attack",
            1,
            "Once per turn, deal extra damage when you hit with a Finesse or Ranged weapon "
            "with Advantage, or with an ally within 5 feet. The dice grow with level.",
            level_table=_table(
                ("Sneak Attack",),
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
            "You know Thieves' Cant and one other language of your choice.",
        ),
        F(
            "Weapon Mastery",
            1,
            "Use the mastery properties of two kinds of weapons you are proficient with. You "
            "can change them after a Long Rest.",
            choice_kind="mastery",
            choice_count=2,
            choice_count_kind="fixed",
            choice_from=(),
        ),
        F(
            "Cunning Action",
            2,
            "As a Bonus Action, you can Dash, Disengage or Hide.",
        ),
        _subclass("Rogue"),
        F(
            "Steady Aim",
            3,
            "As a Bonus Action, gain Advantage on your next attack this turn. You can't "
            "have moved, and your Speed is 0 until the end of the turn.",
        ),
        _asi(4),
        F(
            "Cunning Strike",
            5,
            "When you deal Sneak Attack damage, give up dice to add an effect: Poison, Trip "
            "or Withdraw. Each costs 1d6.",
        ),
        F(
            "Uncanny Dodge",
            5,
            "When an attacker you can see hits you, use a Reaction to halve the damage.",
        ),
        F(
            "Expertise (level 6)",
            6,
            "Gain Expertise in two more skills you are proficient in.",
            choice_kind="expertise",
            choice_count=2,
        ),
        F(
            "Evasion",
            7,
            "On a successful Dexterity save for half damage you take none, and on a failed "
            "one you take half.",
        ),
        F(
            "Reliable Talent",
            7,
            "When you make a check using a skill or tool proficiency, treat a d20 roll of 9 "
            "or lower as a 10.",
        ),
        _asi(8, "Ability Score Improvement (level 8)"),
        _asi(10, "Ability Score Improvement (level 10)"),
        F(
            "Improved Cunning Strike",
            11,
            "You can use up to two Cunning Strike effects on one Sneak Attack.",
        ),
        _asi(12, "Ability Score Improvement (level 12)"),
        F(
            "Devious Strikes",
            14,
            "Add Daze (2d6), Knock Out (6d6) and Obscure (3d6) to your Cunning Strike options.",
        ),
        F(
            "Slippery Mind",
            15,
            "You gain proficiency in Wisdom and Charisma saving throws.",
            grants_saves=("wisdom", "charisma"),
        ),
        _asi(16, "Ability Score Improvement (level 16)"),
        F(
            "Elusive",
            18,
            "No attack roll has Advantage against you unless you are Incapacitated.",
        ),
        _boon("Boon of the Night Spirit"),
        F(
            "Stroke of Luck",
            20,
            "If you fail a D20 Test, turn the roll into a 20. Use it once per Short or Long Rest.",
            uses_kind="fixed",
            uses_count=1,
            recharge="short_or_long",
        ),
    ),
    subclasses=(
        SrdSubclass(
            name="Thief",
            description=(
                "A mix of burglar, treasure hunter and explorer. Thieves improve their agility "
                "and stealth and get the most from magic items."
            ),
            features=(
                F(
                    "Fast Hands",
                    3,
                    "As a Bonus Action, make a Sleight of Hand check to pick a lock, disarm a "
                    "trap or pick a pocket, or take the Utilize or Magic action.",
                ),
                F(
                    "Second-Story Work",
                    3,
                    "You gain a Climb Speed equal to your Speed. You can use Dexterity "
                    "instead of Strength for jump distance.",
                ),
                F(
                    "Supreme Sneak",
                    9,
                    "You gain the Stealth Attack Cunning Strike option (1d6). It keeps you "
                    "Invisible if you end the turn behind Three-Quarters or Total Cover.",
                ),
                F(
                    "Use Magic Device",
                    13,
                    "Attune to four magic items. Charge use may be free on a 6 on 1d6. You can "
                    "use any Spell Scroll, with an Arcana check for levels above 1.",
                ),
                F(
                    "Thief's Reflexes",
                    17,
                    "You take two turns in the first round of combat, the second at your "
                    "Initiative minus 10.",
                ),
            ),
        ),
    ),
)

CLASSES = (PALADIN, RANGER, ROGUE)

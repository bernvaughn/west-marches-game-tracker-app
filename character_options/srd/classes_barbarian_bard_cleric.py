"""SRD 5.2.1 data for the Barbarian, Bard and Cleric classes and their SRD subclass.

Source: System Reference Document 5.2.1 (SRD_CC_v5.2.1.pdf, from
https://www.dndbeyond.com/srd), pages 28-40. Barbarian and Path of the Berserker are on pages
28-30, Bard and College of Lore on pages 31-35, Cleric and Life Domain on pages 36-40.
Licence: Creative Commons Attribution 4.0 International (CC-BY-4.0).
Wizards of the Coast LLC owns the SRD. The text here is a short summary of it.

Naming: a repeated feature name keeps the SRD heading the first time and gets " (level N)"
after that, because a source may not repeat a name. "Subclass feature" rows of a class table
belong to the subclass, not the class. Weapon training, spellcasting, spell lists and
scaling numbers stay as text, except the uses, recharge and level-table fields.
"""

from character_options.srd import SrdClass, SrdFeature, SrdOption, SrdSubclass, raise_score

F = SrdFeature


def _armor(*keys):
    return tuple({"target": "armor_training", "key": key, "amount": "proficient"} for key in keys)


def _train(*keys):
    return tuple({"target": "weapon_training", "key": key, "amount": "proficient"} for key in keys)


_ARMOR = {
    "Barbarian": ("light", "medium", "shield"),
    "Bard": ("light",),
    "Cleric": ("light", "medium", "shield"),
}
_TRAINING = {"Barbarian": ("simple", "martial"), "Bard": ("simple",), "Cleric": ("simple",)}


def _table(columns, *rows):
    """Build a level table. Each row is (level, value, ...); a row holds until the next."""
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


def _boon(recommended):
    return F(
        "Epic Boon",
        19,
        f"Gain an Epic Boon feat or another feat you qualify for. {recommended} is recommended.",
        choice_kind="feat",
        choice_count=1,
        choice_from=("epic_boon",),
        recommended_pick=recommended,
    )


def _subclass(cls):
    return F(
        f"{cls} Subclass",
        3,
        f"Pick a {cls} subclass. It grants features at certain {cls} levels.",
        choice_kind="subclass",
        choice_count=1,
    )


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
        _core(
            "Barbarian",
            ("strength", "constitution"),
            2,
            BARBARIAN_SKILLS,
            "D12 Hit Die. Proficient with Simple and Martial weapons, Light and Medium armor, "
            "and Shields. Primary ability is Strength.",
        ),
        F(
            "Rage",
            1,
            "As a Bonus Action out of Heavy armor, enter a Rage. You gain damage resistance, "
            "bonus Strength damage and Advantage on Strength checks and saves, but cannot "
            "cast spells. Uses and damage scale by level.",
            uses_kind="table",
            resource="rage",
            recharge="short_one",
            level_table=_table(
                ["Rages", "Rage Damage"],
                (1, "2", "+2"),
                (3, "3", "+2"),
                (6, "4", "+2"),
                (9, "4", "+3"),
                (12, "5", "+3"),
                (16, "5", "+4"),
                (17, "6", "+4"),
            ),
        ),
        F(
            "Unarmored Defense",
            1,
            "Without armor, your base AC is 10 plus your Dexterity and Constitution "
            "modifiers. You can use a Shield.",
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
            "Weapon Mastery",
            1,
            "Use the mastery properties of two kinds of Simple or Martial Melee weapons. You "
            "can change one after a Long Rest. More kinds at higher levels.",
            choice_kind="mastery",
            choice_count=0,
            choice_count_kind="table",
            choice_from=("simple_melee", "martial_melee"),
            level_table=_table(["Weapon Mastery"], (1, "2"), (4, "3"), (10, "4")),
        ),
        F(
            "Danger Sense",
            2,
            "You have Advantage on Dexterity saving throws unless Incapacitated.",
        ),
        F(
            "Reckless Attack",
            2,
            "On your first attack of a turn, gain Advantage on Strength attacks until your "
            "next turn. Attacks against you also have Advantage.",
        ),
        _subclass("Barbarian"),
        F(
            "Primal Knowledge",
            3,
            "Gain one more skill from the Barbarian skill list. While Raging, you can make "
            "some skill checks as Strength checks.",
            choice_kind="skill",
            choice_count=1,
            choice_from=BARBARIAN_SKILLS,
        ),
        _asi(4),
        F(
            "Extra Attack",
            5,
            "You can attack twice when you take the Attack action.",
        ),
        F(
            "Fast Movement",
            5,
            "Your Speed increases by 10 feet while you do not wear Heavy armor.",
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
            "You have Advantage on Initiative rolls.",
            effects=({"target": "initiative", "amount": "advantage"},),
        ),
        F(
            "Instinctive Pounce",
            7,
            "As part of the Bonus Action that starts your Rage, you can move up to half your "
            "Speed.",
        ),
        _asi(8, "Ability Score Improvement (level 8)"),
        F(
            "Brutal Strike",
            9,
            "When you use Reckless Attack, forgo Advantage on one Strength attack. If it "
            "hits, add 1d10 damage and one Brutal Strike effect: Forceful Blow or Hamstring "
            "Blow.",
            level_table=_table(["Extra damage"], (9, "1d10"), (17, "2d10")),
        ),
        F(
            "Relentless Rage",
            11,
            "If you drop to 0 Hit Points while Raging, make a DC 10 Constitution save to "
            "instead have Hit Points equal to twice your Barbarian level. The DC rises by 5 "
            "per use.",
            recharge="short_or_long",
        ),
        _asi(12, "Ability Score Improvement (level 12)"),
        F(
            "Improved Brutal Strike",
            13,
            "Staggering Blow and Sundering Blow join your Brutal Strike effect options.",
        ),
        F(
            "Persistent Rage",
            15,
            "Regain all Rage uses when you roll Initiative, once per Long Rest. Your Rage "
            "lasts 10 minutes without extending and ends early only if Unconscious or in "
            "Heavy armor.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        _asi(16, "Ability Score Improvement (level 16)"),
        F(
            "Improved Brutal Strike (level 17)",
            17,
            "Brutal Strike extra damage rises to 2d10, and you can apply two different "
            "Brutal Strike effects.",
        ),
        F(
            "Indomitable Might",
            18,
            "If your Strength check or save total is less than your Strength score, use the "
            "score instead.",
        ),
        _boon("Boon of Irresistible Offense"),
        F(
            "Primal Champion",
            20,
            "Your Strength and Constitution scores increase by 4, to a maximum of 25.",
            effects=(raise_score("strength", 4, 25), raise_score("constitution", 4, 25)),
        ),
    ),
    subclasses=(
        SrdSubclass(
            name="Path of the Berserker",
            description=(
                "Barbarians who direct their Rage toward violence. Their path is one of "
                "untrammeled fury, and they thrill in the chaos of battle."
            ),
            features=(
                F(
                    "Frenzy",
                    3,
                    "If you use Reckless Attack while Raging, the first target you hit with "
                    "a Strength attack takes extra d6 damage, one die per Rage Damage bonus.",
                ),
                F(
                    "Mindless Rage",
                    6,
                    "While Raging you are immune to the Charmed and Frightened conditions. "
                    "Entering a Rage ends them.",
                ),
                F(
                    "Retaliation",
                    10,
                    "When a creature within 5 feet damages you, use a Reaction to make one "
                    "melee attack against it.",
                ),
                F(
                    "Intimidating Presence",
                    14,
                    "As a Bonus Action, frighten creatures in a 30-foot Emanation unless "
                    "they pass a Wisdom save. Once per Long Rest, or spend a Rage use.",
                    uses_kind="fixed",
                    uses_count=1,
                    recharge="long",
                    restore_with={"kind": "resource", "resource": "rage", "amount": 1},
                ),
            ),
        ),
    ),
)

BARD = SrdClass(
    name="Bard",
    features=(
        _core(
            "Bard",
            ("dexterity", "charisma"),
            3,
            (),
            "D8 Hit Die. Proficient with Simple weapons, Light armor and three Musical "
            "Instruments. Choose any three skills. Primary ability is Charisma.",
        ),
        F(
            "Bardic Inspiration",
            1,
            "As a Bonus Action, give a creature within 60 feet a die to add to a failed D20 "
            "Test within an hour. Uses equal your Charisma modifier. The die grows with level.",
            uses_kind="ability",
            uses_ability="charisma",
            resource="bardic_inspiration",
            recharge="long",
            level_table=_table(["Bardic Die"], (1, "d6"), (5, "d8"), (10, "d10"), (15, "d12")),
        ),
        F(
            "Spellcasting",
            1,
            "You prepare Bard spells and cast them with spell slots. Charisma is your "
            "spellcasting ability, and a Musical Instrument is your focus.",
            level_table=_table(
                ["Cantrips", "Prepared Spells"],
                (1, "2", "4"),
                (2, "2", "5"),
                (3, "2", "6"),
                (4, "3", "7"),
                (5, "3", "9"),
                (6, "3", "10"),
                (7, "3", "11"),
                (8, "3", "12"),
                (9, "3", "14"),
                (10, "4", "15"),
                (11, "4", "16"),
                (13, "4", "17"),
                (15, "4", "18"),
                (17, "4", "19"),
                (18, "4", "20"),
                (19, "4", "21"),
                (20, "4", "22"),
            ),
            effects=({"target": "spellcasting", "key": "charisma", "amount": "full_caster"},),
        ),
        F(
            "Expertise",
            2,
            "Gain Expertise in two of your skill proficiencies.",
            choice_kind="expertise",
            choice_count=2,
        ),
        F(
            "Jack of All Trades",
            2,
            "Add half your Proficiency Bonus to ability checks that use a skill you lack.",
            effects=({"target": "skill", "key": "all", "amount": "half_proficiency"},),
        ),
        _subclass("Bard"),
        _asi(4),
        F(
            "Font of Inspiration",
            5,
            "Regain all Bardic Inspiration uses on a Short or Long Rest. You can also "
            "expend a spell slot to regain one use.",
            recharge="short_or_long",
        ),
        F(
            "Countercharm",
            7,
            "As a Reaction, make you or a creature within 30 feet reroll a failed save "
            "against Charmed or Frightened, with Advantage.",
        ),
        _asi(8, "Ability Score Improvement (level 8)"),
        F(
            "Expertise (level 9)",
            9,
            "Gain Expertise in two more of your skill proficiencies.",
            choice_kind="expertise",
            choice_count=2,
        ),
        F(
            "Magical Secrets",
            10,
            "Choose new prepared spells from the Bard, Cleric, Druid and Wizard spell "
            "lists. They count as Bard spells for you.",
        ),
        _asi(12, "Ability Score Improvement (level 12)"),
        _asi(16, "Ability Score Improvement (level 16)"),
        F(
            "Superior Inspiration",
            18,
            "When you roll Initiative, regain Bardic Inspiration uses until you have two.",
        ),
        _boon("Boon of Spell Recall"),
        F(
            "Words of Creation",
            20,
            "You always have Power Word Heal and Power Word Kill prepared. You can target a "
            "second creature within 10 feet of the first.",
        ),
    ),
    subclasses=(
        SrdSubclass(
            name="College of Lore",
            description=(
                "Bards who collect spells and secrets from scholarly tomes, mystical rites "
                "and peasant tales, and share them in libraries and at festivals."
            ),
            features=(
                F(
                    "Bonus Proficiencies",
                    3,
                    "Gain proficiency with three skills of your choice.",
                    choice_kind="skill",
                    choice_count=3,
                ),
                F(
                    "Cutting Words",
                    3,
                    "As a Reaction, spend a Bardic Inspiration die to subtract it from a "
                    "damage roll, ability check or attack roll of a creature within 60 feet.",
                ),
                F(
                    "Magical Discoveries",
                    6,
                    "Learn two spells from the Cleric, Druid or Wizard lists. You always have "
                    "them prepared and can swap one when you gain a Bard level.",
                ),
                F(
                    "Peerless Skill",
                    14,
                    "When you fail an ability check or attack roll, spend a Bardic "
                    "Inspiration die to add it. On a failure the die is not expended.",
                ),
            ),
        ),
    ),
)

CLERIC = SrdClass(
    name="Cleric",
    features=(
        _core(
            "Cleric",
            ("wisdom", "charisma"),
            2,
            ("history", "insight", "medicine", "persuasion", "religion"),
            "D8 Hit Die. Proficient with Simple weapons, Light and Medium armor, and "
            "Shields. Primary ability is Wisdom.",
        ),
        F(
            "Spellcasting",
            1,
            "You prepare Cleric spells and cast them with spell slots. Wisdom is your "
            "spellcasting ability, and a Holy Symbol is your focus.",
            level_table=_table(
                ["Cantrips", "Prepared Spells"],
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
                (15, "5", "18"),
                (17, "5", "19"),
                (18, "5", "20"),
                (19, "5", "21"),
                (20, "5", "22"),
            ),
            effects=({"target": "spellcasting", "key": "wisdom", "amount": "full_caster"},),
        ),
        F(
            "Divine Order",
            1,
            "You dedicate yourself to one sacred role.",
            choice_kind="option",
            choice_count=1,
            options=(
                SrdOption(
                    "Protector",
                    "Gain proficiency with Martial weapons and training with Heavy armor.",
                    effects=_train("martial") + _armor("heavy"),
                ),
                SrdOption(
                    "Thaumaturge",
                    "Know one extra Cleric cantrip. Add your Wisdom modifier (minimum +1) "
                    "to Arcana and Religion checks.",
                ),
            ),
        ),
        F(
            "Channel Divinity",
            2,
            "Use Channel Divinity twice, regaining one use on a Short Rest and all on a "
            "Long Rest. Divine Spark heals or harms with 1d8 plus Wisdom. Turn Undead "
            "frightens Undead within 30 feet.",
            uses_kind="table",
            resource="channel_divinity",
            recharge="short_one",
            level_table=_table(
                ["Channel Divinity", "Divine Spark"],
                (2, "2", "1d8"),
                (6, "3", "1d8"),
                (7, "3", "2d8"),
                (13, "3", "3d8"),
                (18, "4", "4d8"),
            ),
        ),
        _subclass("Cleric"),
        _asi(4),
        F(
            "Sear Undead",
            5,
            "When you use Turn Undead, Undead that fail the save also take Radiant damage "
            "of Wisdom-modifier d8s.",
        ),
        F(
            "Blessed Strikes",
            7,
            "Gain one of two damage options.",
            choice_kind="option",
            choice_count=1,
            options=(
                SrdOption(
                    "Divine Strike",
                    "Once per turn, a weapon hit deals an extra 1d8 Necrotic or Radiant damage.",
                ),
                SrdOption(
                    "Potent Spellcasting",
                    "Add your Wisdom modifier to the damage of Cleric cantrips.",
                ),
            ),
            level_table=_table(["Divine Strike"], (7, "1d8"), (14, "2d8")),
        ),
        _asi(8, "Ability Score Improvement (level 8)"),
        F(
            "Divine Intervention",
            10,
            "As a Magic action, cast a Cleric spell of level 5 or lower without a slot or "
            "Material components. Usable once per Long Rest.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        _asi(12, "Ability Score Improvement (level 12)"),
        F(
            "Improved Blessed Strikes",
            14,
            "Your Blessed Strikes option grows stronger. Divine Strike rises to 2d8. "
            "Potent Spellcasting grants Temporary Hit Points.",
        ),
        _asi(16, "Ability Score Improvement (level 16)"),
        _boon("Boon of Fate"),
        F(
            "Greater Divine Intervention",
            20,
            "Divine Intervention can cast Wish. If you do, you cannot use it again until "
            "you finish 2d4 Long Rests.",
        ),
    ),
    subclasses=(
        SrdSubclass(
            name="Life Domain",
            description=(
                "Clerics who tap into the positive energy that sustains all life. They are "
                "masters of healing."
            ),
            features=(
                F(
                    "Disciple of Life",
                    3,
                    "Healing spells you cast with a slot restore extra Hit Points equal to 2 "
                    "plus the slot's level.",
                ),
                F(
                    "Life Domain Spells",
                    3,
                    "You always have certain spells prepared at Cleric levels 3, 5, 7 and 9, "
                    "such as Aid, Bless, Cure Wounds, Revivify and Death Ward.",
                ),
                F(
                    "Preserve Life",
                    3,
                    "As a Magic action, spend Channel Divinity to restore Hit Points equal to "
                    "five times your Cleric level among Bloodied creatures within 30 feet.",
                ),
                F(
                    "Blessed Healer",
                    6,
                    "When you heal another creature with a spell slot, you regain 2 plus the "
                    "slot's level in Hit Points.",
                ),
                F(
                    "Supreme Healing",
                    17,
                    "When you roll dice to restore Hit Points with a spell or Channel "
                    "Divinity, use the highest number on each die.",
                ),
            ),
        ),
    ),
)

CLASSES = (BARBARIAN, BARD, CLERIC)

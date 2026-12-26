"""SRD 5.1 (2014 rules) data: Druid, Fighter and Monk classes and their SRD subclass.

Source: System Reference Document 5.1 ("SRD 5.1") by Wizards of the Coast LLC,
https://media.dndbeyond.com/compendium-images/srd/5.1/SRD_CC_v5.1.pdf (linked from
https://www.dndbeyond.com/srd). Pages read: Druid 19-22 (Circle of the Land on 21-22),
Fighter 24-25 (Champion on 25), Monk 26-29 (Way of the Open Hand on 28-29).

This work includes material from the System Reference Document 5.1 ("SRD 5.1") by
Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.1 is
licensed under the Creative Commons Attribution 4.0 International License (CC-BY-4.0),
available at https://creativecommons.org/licenses/by/4.0/legalcode.

Descriptions are short summaries in our own words. Spellcasting, weapon, armor and tool
training stay as text. Use counts, rests and class-table columns sit in the number fields.
"""

from character_options.srd import SrdClass, SrdFeature, SrdOption, SrdSubclass
from character_options.srd.edition2014_multiclass_traits import _armor, _train

EDITION = "2014"


def _table(columns, *rows):
    return {
        "columns": list(columns),
        "rows": [{"level": r[0], "values": list(r[1:])} for r in rows],
    }


ASI = (
    "Raise one ability score by 2 or two scores by 1 (maximum 20). If the GM allows "
    "feats, you can take a feat instead."
)


def _asi(level, first=False):
    name = "Ability Score Improvement" if first else f"Ability Score Improvement (level {level})"
    return SrdFeature(name, level, ASI, choice_kind="feat", choice_count=1)


def _subclass(name, level, text):
    return SrdFeature(name, level, text, choice_kind="subclass", choice_count=1)


def _f(name, level, description, **numbers):
    return SrdFeature(name, level, description, **numbers)


def _proficiencies(text, saves, skills, effects=()):
    return SrdFeature(
        "Proficiencies",
        1,
        text,
        grants_saves=saves,
        choice_kind="skill",
        choice_count=2,
        choice_from=skills,
        class_role="first",
        effects=effects,
    )


# One plain line and rule label per fighting style, shared by every class that offers it.
FIGHTING_STYLE_TEXT = {
    "Archery": {
        "plain_line": "You hit more often with bows and other ranged weapons.",
        "rule_label": "+2 to ranged attacks",
    },
    "Defense": {
        "plain_line": "You are harder to hit while you wear armor.",
        "rule_label": "+1 Armor Class",
    },
    "Dueling": {
        "plain_line": "You deal more damage with one weapon held in one hand.",
        "rule_label": "+2 damage, one hand",
    },
    "Great Weapon Fighting": {
        "plain_line": "Your big two-handed weapons rarely roll poor damage.",
        "rule_label": "Reroll low damage dice",
    },
    "Protection": {
        "plain_line": "You use your shield to keep a nearby ally from being hit.",
        "rule_label": "Shield allies from attacks",
    },
    "Two-Weapon Fighting": {
        "plain_line": "Your second weapon hits as hard as your first.",
        "rule_label": "Modifier on off-hand damage",
    },
}

FIGHTING_STYLES = (
    SrdOption(
        "Archery",
        "+2 bonus to attack rolls with ranged weapons.",
        effects=({"target": "attack", "key": "ranged", "amount": "fixed", "value": 2},),
        **FIGHTING_STYLE_TEXT["Archery"],
    ),
    SrdOption(
        "Defense",
        "+1 bonus to AC while you wear armor.",
        effects=({"target": "ac", "amount": "fixed", "value": 1, "condition": "armor"},),
        **FIGHTING_STYLE_TEXT["Defense"],
    ),
    SrdOption(
        "Dueling",
        "+2 bonus to damage with a melee weapon held in one hand when you hold no other weapon.",
        **FIGHTING_STYLE_TEXT["Dueling"],
    ),
    SrdOption(
        "Great Weapon Fighting",
        "Reroll a 1 or 2 on a damage die with a two-handed or versatile melee weapon held in "
        "two hands. You must use the new roll.",
        **FIGHTING_STYLE_TEXT["Great Weapon Fighting"],
    ),
    SrdOption(
        "Protection",
        "While you wield a shield, use your reaction to impose disadvantage on an attack "
        "against a creature within 5 feet of you other than yourself.",
        **FIGHTING_STYLE_TEXT["Protection"],
    ),
    SrdOption(
        "Two-Weapon Fighting",
        "Add your ability modifier to the damage of the second attack when you fight with "
        "two weapons.",
        **FIGHTING_STYLE_TEXT["Two-Weapon Fighting"],
    ),
)


def _land(name, spells):
    text = "; ".join(f"{level}: {pair}" for level, pair in spells)
    return SrdOption(name, f"Circle spells by druid level. {text}.")


LANDS = (
    _land(
        "Arctic",
        (
            ("3rd", "hold person, spike growth"),
            ("5th", "sleet storm, slow"),
            ("7th", "freedom of movement, ice storm"),
            ("9th", "commune with nature, cone of cold"),
        ),
    ),
    _land(
        "Coast",
        (
            ("3rd", "mirror image, misty step"),
            ("5th", "water breathing, water walk"),
            ("7th", "control water, freedom of movement"),
            ("9th", "conjure elemental, scrying"),
        ),
    ),
    _land(
        "Desert",
        (
            ("3rd", "blur, silence"),
            ("5th", "create food and water, protection from energy"),
            ("7th", "blight, hallucinatory terrain"),
            ("9th", "insect plague, wall of stone"),
        ),
    ),
    _land(
        "Forest",
        (
            ("3rd", "barkskin, spider climb"),
            ("5th", "call lightning, plant growth"),
            ("7th", "divination, freedom of movement"),
            ("9th", "commune with nature, tree stride"),
        ),
    ),
    _land(
        "Grassland",
        (
            ("3rd", "invisibility, pass without trace"),
            ("5th", "daylight, haste"),
            ("7th", "divination, freedom of movement"),
            ("9th", "dream, insect plague"),
        ),
    ),
    _land(
        "Mountain",
        (
            ("3rd", "spider climb, spike growth"),
            ("5th", "lightning bolt, meld into stone"),
            ("7th", "stone shape, stoneskin"),
            ("9th", "passwall, wall of stone"),
        ),
    ),
    _land(
        "Swamp",
        (
            ("3rd", "acid arrow, darkness"),
            ("5th", "water walk, stinking cloud"),
            ("7th", "freedom of movement, locate creature"),
            ("9th", "insect plague, scrying"),
        ),
    ),
)

DRUID = SrdClass(
    name="Druid",
    features=(
        _proficiencies(
            "Hit die d8. Light and medium armor and shields (nothing metal). Clubs, daggers, "
            "darts, javelins, maces, quarterstaffs, scimitars, sickles, slings and spears. "
            "Herbalism kit. Choose 2 skills.",
            ("intelligence", "wisdom"),
            (
                "arcana",
                "animal_handling",
                "insight",
                "medicine",
                "nature",
                "perception",
                "religion",
                "survival",
            ),
            # The SRD names ten weapons. Nine of them are simple weapons, so "simple" plus
            # the scimitar is a small, generous approximation (it also adds Greatclub,
            # Handaxe, Light Hammer, Light Crossbow and Shortbow).
            effects=_train("simple", "scimitar") + _armor("light", "medium", "shield"),
        ),
        _f(
            "Druidic",
            1,
            "You know Druidic, the secret druid language. You can speak it and leave hidden "
            "messages that only those who know it spot at once.",
        ),
        _f(
            "Spellcasting",
            1,
            "Cast druid spells using Wisdom. Know cantrips and prepare spells each long rest "
            "(Wisdom modifier plus druid level). You can cast prepared rituals. A druidic "
            "focus works.",
            level_table=_table(["Cantrips"], (1, "2"), (4, "3"), (10, "4")),
            effects=({"target": "spellcasting", "key": "wisdom", "amount": "full_caster"},),
        ),
        _f(
            "Wild Shape",
            2,
            "As an action, take the shape of a beast you have seen. Use it twice between "
            "short or long rests. Max CR and movement limits grow at levels 2, 4 and 8. It "
            "lasts half your druid level in hours. You can't cast spells in beast form.",
            uses_kind="fixed",
            uses_count=2,
            resource="wild_shape",
            recharge="short_or_long",
            level_table=_table(["Max. CR"], (2, "1/4"), (4, "1/2"), (8, "1")),
        ),
        _subclass(
            "Druid Circle",
            2,
            "Choose a druid circle. It grants features at levels 2, 3, 6, 10 and 14.",
        ),
        _f(
            "Wild Shape Improvement",
            4,
            "Wild Shape now allows beasts of CR 1/2 or lower with no flying speed.",
        ),
        _asi(4, first=True),
        _f(
            "Wild Shape Improvement (level 8)",
            8,
            "Wild Shape now allows beasts of CR 1 or lower, with no limits on flying or swimming.",
        ),
        _asi(8),
        _asi(12),
        _asi(16),
        _f(
            "Timeless Body",
            18,
            "Primal magic slows your aging. For every 10 years that pass, you age 1 year.",
        ),
        _f(
            "Beast Spells",
            18,
            "You can cast druid spells while in Wild Shape. You can do the verbal and "
            "somatic parts but can't provide material components.",
        ),
        _asi(19),
        _f(
            "Archdruid",
            20,
            "You can use Wild Shape without limit. You also ignore verbal and somatic "
            "components, and material components with no cost that the spell doesn't consume.",
        ),
    ),
    subclasses=(
        SrdSubclass(
            name="Circle of the Land",
            description="Mystics and sages who guard ancient lore. Your magic is shaped by "
            "the land where you were initiated.",
            features=(
                _f(
                    "Bonus Cantrip",
                    2,
                    "You learn one extra druid cantrip of your choice.",
                ),
                _f(
                    "Natural Recovery",
                    2,
                    "On a short rest, recover expended spell slots with a combined level up to "
                    "half your druid level (rounded up). No slot can be 6th level or higher. "
                    "Usable once per long rest.",
                    uses_kind="fixed",
                    uses_count=1,
                    recharge="long",
                ),
                SrdFeature(
                    "Circle Spells",
                    3,
                    "Choose your land. At druid levels 3, 5, 7 and 9 you gain two circle "
                    "spells for it. They are always prepared and don't count against your "
                    "prepared spells.",
                    choice_kind="option",
                    choice_count=1,
                    options=LANDS,
                ),
                _f(
                    "Land's Stride",
                    6,
                    "Nonmagical difficult terrain costs you no extra movement. You pass "
                    "through nonmagical plants unharmed and have advantage on saves against "
                    "magical plants that impede movement.",
                ),
                _f(
                    "Nature's Ward",
                    10,
                    "Elementals and fey can't charm or frighten you. You are immune to poison "
                    "and disease.",
                ),
                _f(
                    "Nature's Sanctuary",
                    14,
                    "A beast or plant that attacks you must make a Wisdom save against your "
                    "spell save DC. On a failure it picks another target or the attack misses. "
                    "On a success it is immune for 24 hours.",
                ),
            ),
        ),
    ),
)

FIGHTER = SrdClass(
    name="Fighter",
    features=(
        _proficiencies(
            "Hit die d10. All armor and shields. Simple and martial weapons. No tools. "
            "Choose 2 skills.",
            ("strength", "constitution"),
            (
                "acrobatics",
                "animal_handling",
                "athletics",
                "history",
                "insight",
                "intimidation",
                "perception",
                "survival",
            ),
            effects=_train("simple", "martial") + _armor("light", "medium", "heavy", "shield"),
        ),
        SrdFeature(
            "Fighting Style",
            1,
            "Choose a fighting style. You can't take the same style twice, even if you "
            "choose again later.",
            choice_kind="option",
            choice_count=1,
            options=FIGHTING_STYLES,
        ),
        _f(
            "Second Wind",
            1,
            "Bonus action: regain 1d10 plus your fighter level in hit points. Once per "
            "short or long rest.",
            uses_kind="fixed",
            uses_count=1,
            recharge="short_or_long",
        ),
        _f(
            "Action Surge",
            2,
            "On your turn, take one extra action. Once per short or long rest.",
            recharge="short_or_long",
            level_table=_table(["Uses"], (2, "1"), (17, "2")),
        ),
        _subclass(
            "Martial Archetype",
            3,
            "Choose a martial archetype. It grants features at levels 3, 7, 10, 15 and 18.",
        ),
        _asi(4, first=True),
        _f(
            "Extra Attack",
            5,
            "You attack twice, not once, when you take the Attack action.",
        ),
        _asi(6),
        _asi(8),
        _f(
            "Indomitable",
            9,
            "Reroll a failed saving throw and keep the new roll. Once per long rest.",
            recharge="long",
            level_table=_table(["Uses"], (9, "1"), (13, "2"), (17, "3")),
        ),
        _f("Extra Attack (2)", 11, "You attack three times when you take the Attack action."),
        _asi(12),
        _f("Indomitable (two uses)", 13, "You can use Indomitable twice between long rests."),
        _asi(14),
        _asi(16),
        _f(
            "Indomitable (three uses)",
            17,
            "You can use Indomitable three times between long rests.",
        ),
        _f(
            "Action Surge (two uses)",
            17,
            "You can use Action Surge twice before a rest, but only once per turn.",
        ),
        _asi(19),
        _f("Extra Attack (3)", 20, "You attack four times when you take the Attack action."),
    ),
    subclasses=(
        SrdSubclass(
            name="Champion",
            description="Raw physical power honed to deadly perfection through rigorous "
            "training and physical excellence.",
            features=(
                _f(
                    "Improved Critical",
                    3,
                    "Your weapon attacks score a critical hit on a roll of 19 or 20.",
                ),
                _f(
                    "Remarkable Athlete",
                    7,
                    "Add half your proficiency bonus (round up) to Strength, Dexterity and "
                    "Constitution checks that don't already use it. Running long jumps go "
                    "farther by your Strength modifier in feet.",
                ),
                SrdFeature(
                    "Additional Fighting Style",
                    10,
                    "Choose a second Fighting Style. Do not pick the style you took at level 1.",
                    choice_kind="option",
                    choice_count=1,
                    options=FIGHTING_STYLES,
                ),
                _f(
                    "Superior Critical",
                    15,
                    "Your weapon attacks score a critical hit on a roll of 18 to 20.",
                ),
                _f(
                    "Survivor",
                    18,
                    "At the start of each turn, if you have at most half your hit points and "
                    "at least 1, regain 5 plus your Constitution modifier in hit points.",
                ),
            ),
        ),
    ),
)

MONK = SrdClass(
    name="Monk",
    features=(
        _proficiencies(
            "Hit die d8. No armor. Simple weapons and shortswords. One type of artisan's "
            "tools or one musical instrument. Choose 2 skills.",
            ("strength", "dexterity"),
            ("acrobatics", "athletics", "history", "insight", "religion", "stealth"),
            effects=_train("simple", "shortsword"),
        ),
        _f(
            "Unarmored Defense",
            1,
            "Without armor or a shield, your AC is 10 plus your Dexterity and Wisdom modifiers.",
            effects=(
                {
                    "target": "ac_base",
                    "amount": "ability_mod",
                    "ability": "wisdom",
                    "value": 0,
                    "condition": "no_armor_no_shield",
                },
            ),
        ),
        _f(
            "Martial Arts",
            1,
            "Unarmed and with monk weapons (no armor or shield): use Dexterity for attacks "
            "and damage, roll a martial arts die (d4, grows with level) and make one "
            "unarmed strike as a bonus action after the Attack action.",
            level_table=_table(["Martial Arts"], (1, "1d4"), (5, "1d6"), (11, "1d8"), (17, "1d10")),
        ),
        _f(
            "Ki",
            2,
            "Gain ki points equal to your monk level, regained on a short or long rest. "
            "Spend them on Flurry of Blows (two unarmed strikes as a bonus action), Patient "
            "Defense (Dodge as a bonus action) and Step of the Wind (Disengage or Dash as a "
            "bonus action, doubled jump). Ki save DC is 8 plus proficiency and Wisdom.",
            uses_kind="table",
            resource="focus_points",
            recharge="short_or_long",
            level_table=_table(
                ["Ki Points"],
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
        _f(
            "Unarmored Movement",
            2,
            "Your speed rises by 10 feet while you wear no armor and hold no shield. The "
            "bonus grows at levels 6, 10, 14 and 18.",
            effects=(
                {
                    "target": "speed",
                    "amount": "level_table",
                    "condition": "no_armor_no_shield",
                },
            ),
            level_table=_table(
                ["Unarmored Movement"],
                (2, "+10 ft."),
                (6, "+15 ft."),
                (10, "+20 ft."),
                (14, "+25 ft."),
                (18, "+30 ft."),
            ),
        ),
        _subclass(
            "Monastic Tradition",
            3,
            "Choose a monastic tradition. It grants features at levels 3, 6, 11 and 17.",
        ),
        _f(
            "Deflect Missiles",
            3,
            "Reaction: reduce ranged weapon damage by 1d10 plus Dexterity modifier plus monk "
            "level. At 0 damage you can catch the missile and spend 1 ki to throw it back.",
        ),
        _f(
            "Slow Fall",
            4,
            "Reaction: reduce falling damage by five times your monk level.",
        ),
        _asi(4, first=True),
        _f(
            "Extra Attack",
            5,
            "You attack twice, not once, when you take the Attack action.",
        ),
        _f(
            "Stunning Strike",
            5,
            "When you hit with a melee weapon attack, spend 1 ki. The target makes a "
            "Constitution save or is stunned until the end of your next turn.",
        ),
        _f(
            "Ki-Empowered Strikes",
            6,
            "Your unarmed strikes count as magical against resistance and immunity to "
            "nonmagical attacks.",
        ),
        _f(
            "Evasion",
            7,
            "On a Dexterity save for half damage, take none on a success and half on a failure.",
        ),
        _f(
            "Stillness of Mind",
            7,
            "Action: end one effect on yourself that charms or frightens you.",
        ),
        _asi(8),
        _f(
            "Unarmored Movement Improvement",
            9,
            "You can move along vertical surfaces and across liquids on your turn without falling.",
        ),
        _f("Purity of Body", 10, "You are immune to disease and poison."),
        _asi(12),
        _f(
            "Tongue of the Sun and Moon",
            13,
            "You understand all spoken languages, and any creature that knows a language "
            "understands you.",
        ),
        SrdFeature(
            "Diamond Soul",
            14,
            "You are proficient in all saving throws. When you fail a save, spend 1 ki to "
            "reroll it and keep the new result.",
            grants_saves=(
                "strength",
                "dexterity",
                "constitution",
                "intelligence",
                "wisdom",
                "charisma",
            ),
        ),
        _f(
            "Timeless Body",
            15,
            "You suffer no frailty of old age and can't be aged magically. You no longer "
            "need food or water.",
        ),
        _asi(16),
        _f(
            "Empty Body",
            18,
            "Action, 4 ki: become invisible for 1 minute with resistance to all damage but "
            "force. Or spend 8 ki to cast astral projection with no material components, "
            "alone.",
        ),
        _asi(19),
        _f(
            "Perfect Self",
            20,
            "When you roll initiative with no ki points left, regain 4 ki points.",
        ),
    ),
    subclasses=(
        SrdSubclass(
            name="Way of the Open Hand",
            description="Masters of martial arts combat, armed or unarmed. They push and trip "
            "foes, heal with ki and meditate to guard themselves.",
            features=(
                _f(
                    "Open Hand Technique",
                    3,
                    "When you hit with a Flurry of Blows attack, impose one effect: Dexterity "
                    "save or knocked prone; Strength save or pushed 15 feet; or no reactions "
                    "until the end of your next turn.",
                ),
                _f(
                    "Wholeness of Body",
                    6,
                    "Action: regain hit points equal to three times your monk level. Once per "
                    "long rest.",
                    uses_kind="fixed",
                    uses_count=1,
                    recharge="long",
                ),
                _f(
                    "Tranquility",
                    11,
                    "After a long rest, gain the effect of sanctuary until your next long "
                    "rest. The save DC is 8 plus Wisdom modifier plus proficiency bonus.",
                ),
                _f(
                    "Quivering Palm",
                    17,
                    "When you hit with an unarmed strike, spend 3 ki to start lethal "
                    "vibrations that last a number of days equal to your monk level. Later, "
                    "use an action to end them. The target makes a Constitution save. On a "
                    "failure it drops to 0 hit points. On a success it takes 10d10 necrotic "
                    "damage. One target at a time.",
                ),
            ),
        ),
    ),
)

CLASSES = (DRUID, FIGHTER, MONK)

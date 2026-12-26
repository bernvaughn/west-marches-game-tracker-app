"""SRD 5.2.1 data: Druid, Fighter and Monk classes and their SRD subclass.

Source: System Reference Document 5.2.1 ("SRD 5.2.1") by Wizards of the Coast LLC,
https://media.dndbeyond.com/compendium-images/srd/5.2/SRD_CC_v5.2.1.pdf (linked from
https://www.dndbeyond.com/srd). Pages read: Druid 41-46 (Circle of the Land on 46),
Fighter 47-49 (Champion on 49), Monk 49-52 (Warrior of the Open Hand on 52).

This work includes material from the System Reference Document 5.2.1 ("SRD 5.2.1") by
Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is
licensed under the Creative Commons Attribution 4.0 International License (CC-BY-4.0),
available at https://creativecommons.org/licenses/by/4.0/legalcode.

Descriptions are short summaries. Spellcasting, tool training and
scaling numbers stay as text, except the uses, recharge and level-table fields.
"""

from character_options.srd import SrdClass, SrdFeature, SrdOption, SrdSubclass, raise_score

ASI = "Gain the Ability Score Improvement feat or another feat you qualify for."


def _armor(*keys):
    return tuple({"target": "armor_training", "key": key, "amount": "proficient"} for key in keys)


def _train(*keys):
    return tuple({"target": "weapon_training", "key": key, "amount": "proficient"} for key in keys)


def _table(columns, *rows):
    """Build a level table. Each row is (level, value, ...); a row holds until the next."""
    return {
        "columns": list(columns),
        "rows": [{"level": r[0], "values": list(r[1:])} for r in rows],
    }


def _asi(level, first=False):
    name = "Ability Score Improvement" if first else f"Ability Score Improvement (level {level})"
    return SrdFeature(name, level, ASI, choice_kind="feat", choice_count=1)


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


def _subclass(cls, level, text):
    return SrdFeature(f"{cls} Subclass", level, text, choice_kind="subclass", choice_count=1)


def _f(name, level, description, **fields):
    return SrdFeature(name, level, description, **fields)


DRUID = SrdClass(
    name="Druid",
    features=(
        SrdFeature(
            "Core Druid Traits",
            1,
            "Hit die d8. Saves: Intelligence and Wisdom. Choose 2 skills. Simple weapons, "
            "light armor, shields and Herbalism Kit.",
            grants_saves=("intelligence", "wisdom"),
            effects=_train("simple") + _armor("light", "shield"),
            choice_kind="skill",
            choice_count=2,
            choice_from=(
                "animal_handling",
                "arcana",
                "insight",
                "medicine",
                "nature",
                "perception",
                "religion",
                "survival",
            ),
            class_role="first",
        ),
        _f(
            "Spellcasting",
            1,
            "Cast Druid spells using Wisdom. Know cantrips, prepare level 1+ spells from the "
            "Druid list, and use spell slots as the class table shows. A Druidic Focus works.",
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
            effects=({"target": "spellcasting", "key": "wisdom", "amount": "full_caster"},),
        ),
        _f(
            "Druidic",
            1,
            "You know Druidic, the secret druid language, and can leave hidden messages. You "
            "always have Speak with Animals prepared.",
        ),
        SrdFeature(
            "Primal Order",
            1,
            "Choose a sacred role: Magician or Warden.",
            choice_kind="option",
            choice_count=1,
            options=(
                SrdOption(
                    "Magician",
                    "One extra Druid cantrip and a bonus to Arcana and Nature checks equal to "
                    "your Wisdom modifier (minimum +1).",
                ),
                SrdOption(
                    "Warden",
                    "Proficiency with Martial weapons and Medium armor training.",
                    effects=_train("martial") + _armor("medium"),
                ),
            ),
        ),
        _f(
            "Wild Shape",
            2,
            "Bonus Action: shape-shift into a known Beast form for half your Druid level in "
            "hours. Uses, known forms and max CR grow with level. Gain Temporary Hit Points "
            "equal to your Druid level.",
            uses_kind="table",
            resource="wild_shape",
            recharge="short_one",
            level_table=_table(
                ["Wild Shape", "Known Forms", "Max CR", "Fly Speed"],
                (2, "2", "4", "1/4", "No"),
                (4, "2", "6", "1/2", "No"),
                (6, "3", "6", "1/2", "No"),
                (8, "3", "8", "1", "Yes"),
                (17, "4", "8", "1", "Yes"),
            ),
        ),
        _f(
            "Wild Companion",
            2,
            "Magic action: expend a spell slot or a Wild Shape use to cast Find Familiar "
            "without Material components. The familiar is Fey.",
        ),
        _subclass("Druid", 3, "Choose a Druid subclass."),
        _asi(4, first=True),
        _f(
            "Wild Resurgence",
            5,
            "Once per turn with no Wild Shape uses left, expend a spell slot to regain one. "
            "Once per Long Rest, expend a Wild Shape use to gain a level 1 spell slot.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        SrdFeature(
            "Elemental Fury",
            7,
            "Choose one option: Potent Spellcasting or Primal Strike.",
            choice_kind="option",
            choice_count=1,
            options=(
                SrdOption(
                    "Potent Spellcasting", "Add your Wisdom modifier to Druid cantrip damage."
                ),
                SrdOption(
                    "Primal Strike",
                    "Once per turn on a weapon or Beast attack hit, deal extra 1d8 Cold, Fire, "
                    "Lightning or Thunder damage.",
                ),
            ),
            level_table=_table(["Primal Strike"], (7, "1d8"), (15, "2d8")),
        ),
        _asi(8),
        _asi(12),
        _f(
            "Improved Elemental Fury",
            15,
            "Your Elemental Fury option grows: cantrip range +300 feet, or Primal Strike "
            "extra damage becomes 2d8.",
        ),
        _asi(16),
        _f(
            "Beast Spells",
            18,
            "You can cast spells while in Wild Shape, except spells with costly or consumed "
            "Material components.",
        ),
        _epic_boon("Boon of Dimensional Travel"),
        _f(
            "Archdruid",
            20,
            "Regain a Wild Shape use on Initiative if you have none. Once per Long Rest "
            "convert Wild Shape uses into a spell slot. You age more slowly.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
    ),
    subclasses=(
        SrdSubclass(
            name="Circle of the Land",
            description="Mystics and sages who guard ancient knowledge and draw on the "
            "magic of the land: arid, polar, temperate or tropical.",
            features=(
                _f(
                    "Circle of the Land Spells",
                    3,
                    "Choose arid, polar, temperate or tropical land. You have its Circle "
                    "spells prepared for your Druid level. The SRD lets you change the land "
                    "after a Long Rest: change this pick in the build.",
                    choice_kind="option",
                    choice_count=1,
                    options=(
                        SrdOption(
                            "Arid Land",
                            "Druid level 3: Blur, Burning Hands, Fire Bolt. 5: Fireball. "
                            "7: Blight. 9: Wall of Stone.",
                        ),
                        SrdOption(
                            "Polar Land",
                            "Druid level 3: Fog Cloud, Hold Person, Ray of Frost. 5: Sleet "
                            "Storm. 7: Ice Storm. 9: Cone of Cold.",
                        ),
                        SrdOption(
                            "Temperate Land",
                            "Druid level 3: Misty Step, Shocking Grasp, Sleep. 5: Lightning "
                            "Bolt. 7: Freedom of Movement. 9: Tree Stride.",
                        ),
                        SrdOption(
                            "Tropical Land",
                            "Druid level 3: Acid Splash, Ray of Sickness, Web. 5: Stinking "
                            "Cloud. 7: Polymorph. 9: Insect Plague.",
                        ),
                    ),
                ),
                _f(
                    "Land's Aid",
                    3,
                    "Magic action, expend a Wild Shape use: a 10-foot Sphere within 60 feet "
                    "deals 2d6 Necrotic damage (Con save for half) and heals one creature "
                    "2d6. Grows to 3d6 at level 10 and 4d6 at level 14.",
                    level_table=_table(
                        ["Damage and healing"], (3, "2d6"), (10, "3d6"), (14, "4d6")
                    ),
                ),
                _f(
                    "Natural Recovery",
                    6,
                    "Cast one prepared Circle spell free once per Long Rest. After a Short "
                    "Rest, recover spell slots up to half your Druid level combined, once "
                    "per Long Rest.",
                    uses_kind="fixed",
                    uses_count=1,
                    recharge="long",
                ),
                _f(
                    "Nature's Ward",
                    10,
                    "Immune to Poisoned. Resistance to a damage type set by your land: Fire "
                    "(arid), Cold (polar), Lightning (temperate), Poison (tropical).",
                ),
                _f(
                    "Nature's Sanctuary",
                    14,
                    "Magic action, expend a Wild Shape use: a 15-foot Cube of spectral "
                    "trees gives you and allies Half Cover and your Nature's Ward "
                    "resistance for 1 minute.",
                ),
            ),
        ),
    ),
)

FIGHTER = SrdClass(
    name="Fighter",
    features=(
        SrdFeature(
            "Core Fighter Traits",
            1,
            "Hit die d10. Saves: Strength and Constitution. Choose 2 skills. Simple and "
            "Martial weapons, all armor and shields.",
            grants_saves=("strength", "constitution"),
            effects=_train("simple", "martial") + _armor("light", "medium", "heavy", "shield"),
            choice_kind="skill",
            choice_count=2,
            choice_from=(
                "acrobatics",
                "animal_handling",
                "athletics",
                "history",
                "insight",
                "intimidation",
                "persuasion",
                "perception",
                "survival",
            ),
            class_role="first",
        ),
        SrdFeature(
            "Fighting Style",
            1,
            "Gain a Fighting Style feat of your choice. You can replace it when you gain a "
            "Fighter level.",
            choice_kind="feat",
            choice_count=1,
            choice_from=("fighting_style",),
        ),
        _f(
            "Second Wind",
            1,
            "Bonus Action: regain 1d10 plus your Fighter level Hit Points. Two uses at "
            "first; more at higher levels. Regain one on a Short Rest, all on a Long Rest.",
            recharge="long",
            level_table=_table(["Second Wind"], (1, "2"), (4, "3"), (10, "4")),
        ),
        _f(
            "Weapon Mastery",
            1,
            "Use the mastery properties of three kinds of Simple or Martial weapons. Change "
            "one choice after a Long Rest. More kinds at higher levels.",
            choice_kind="mastery",
            choice_count=0,
            choice_count_kind="table",
            choice_from=(),
            level_table=_table(["Weapon Mastery"], (1, "3"), (4, "4"), (10, "5"), (16, "6")),
        ),
        _f(
            "Action Surge",
            2,
            "On your turn, take one additional action except the Magic action. Once per "
            "Short or Long Rest.",
            recharge="short_or_long",
            level_table=_table(["Uses"], (2, "1"), (17, "2")),
        ),
        _f(
            "Tactical Mind",
            2,
            "When you fail an ability check, expend a Second Wind use to add 1d10. If it "
            "still fails, the use is not spent.",
        ),
        _subclass("Fighter", 3, "Choose a Fighter subclass."),
        _asi(4, first=True),
        _f("Extra Attack", 5, "Attack twice when you take the Attack action."),
        _f(
            "Tactical Shift",
            5,
            "When you use Second Wind, move up to half your Speed without provoking "
            "Opportunity Attacks.",
        ),
        _asi(6),
        _asi(8),
        _f(
            "Indomitable",
            9,
            "Reroll a failed saving throw with a bonus equal to your Fighter level. Once "
            "per Long Rest.",
            recharge="long",
            level_table=_table(["Uses"], (9, "1"), (13, "2"), (17, "3")),
        ),
        _f(
            "Tactical Master",
            9,
            "When you attack with a weapon you have mastery of, replace its property with "
            "Push, Sap or Slow.",
        ),
        _f("Two Extra Attacks", 11, "Attack three times when you take the Attack action."),
        _asi(12),
        _f("Indomitable (two uses)", 13, "You can use Indomitable twice before a Long Rest."),
        _f(
            "Studied Attacks",
            13,
            "After you miss a creature with an attack roll, you have Advantage on your next "
            "attack roll against it before the end of your next turn.",
        ),
        _asi(14),
        _asi(16),
        _f("Action Surge (two uses)", 17, "Use Action Surge twice before a rest, once per turn."),
        _f(
            "Indomitable (three uses)",
            17,
            "You can use Indomitable three times before a Long Rest.",
        ),
        _epic_boon("Boon of Combat Prowess"),
        _f("Three Extra Attacks", 20, "Attack four times when you take the Attack action."),
    ),
    subclasses=(
        SrdSubclass(
            name="Champion",
            description="Pursues physical excellence in combat with rigorous training "
            "to deal devastating blows and withstand peril.",
            features=(
                _f(
                    "Improved Critical",
                    3,
                    "Weapon and Unarmed Strike attack rolls score a Critical Hit on 19 or 20.",
                ),
                _f(
                    "Remarkable Athlete",
                    3,
                    "Advantage on Initiative and Strength (Athletics) checks. After a "
                    "Critical Hit, move up to half your Speed without Opportunity Attacks.",
                    effects=({"target": "initiative", "amount": "advantage"},),
                ),
                SrdFeature(
                    "Additional Fighting Style",
                    7,
                    "Gain another Fighting Style feat of your choice.",
                    choice_kind="feat",
                    choice_count=1,
                    choice_from=("fighting_style",),
                ),
                _f(
                    "Heroic Warrior",
                    10,
                    "In combat, give yourself Heroic Inspiration whenever you start your "
                    "turn without it.",
                ),
                _f(
                    "Superior Critical",
                    15,
                    "Weapon and Unarmed Strike attack rolls score a Critical Hit on 18-20.",
                ),
                _f(
                    "Survivor",
                    18,
                    "Advantage on Death Saving Throws, and 18-20 counts as a 20. While "
                    "Bloodied with at least 1 Hit Point, regain 5 plus Con modifier Hit "
                    "Points each turn.",
                ),
            ),
        ),
    ),
)

MONK = SrdClass(
    name="Monk",
    features=(
        SrdFeature(
            "Core Monk Traits",
            1,
            "Hit die d8. Saves: Strength and Dexterity. Choose 2 skills. Simple weapons and "
            "Light Martial weapons, one artisan's tool or instrument, no armor.",
            grants_saves=("strength", "dexterity"),
            effects=_train("simple", "martial_light"),
            choice_kind="skill",
            choice_count=2,
            choice_from=("acrobatics", "athletics", "history", "insight", "religion", "stealth"),
            class_role="first",
        ),
        _f(
            "Martial Arts",
            1,
            "While unarmed or using Monk weapons without armor or shield: a Bonus Action "
            "Unarmed Strike, a Martial Arts die (d6, grows) and Dexterity for attacks and "
            "damage.",
            level_table=_table(
                ["Martial Arts"], (1, "1d6"), (5, "1d8"), (11, "1d10"), (17, "1d12")
            ),
        ),
        _f(
            "Unarmored Defense",
            1,
            "Without armor or a shield, base AC is 10 plus your Dexterity and Wisdom modifiers.",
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
            "Monk's Focus",
            2,
            "Gain Focus Points equal to your Monk level, regained on a rest. Spend them on "
            "Flurry of Blows, Patient Defense and Step of the Wind. Save DC is 8 plus "
            "Wisdom modifier and Proficiency Bonus.",
            uses_kind="table",
            resource="focus_points",
            recharge="short_or_long",
            level_table=_table(
                ["Focus Points"],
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
            "Speed increases by 10 feet without armor or a shield. The bonus grows at "
            "higher levels.",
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
        _f(
            "Uncanny Metabolism",
            2,
            "On Initiative, regain all Focus Points and Hit Points equal to Monk level plus "
            "a Martial Arts die. Once per Long Rest.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
        _f(
            "Deflect Attacks",
            3,
            "Reaction: reduce damage from a hit that includes Bludgeoning, Piercing or "
            "Slashing by 1d10 plus Dexterity modifier and Monk level. At 0 damage, spend 1 "
            "Focus Point to redirect it.",
        ),
        _subclass("Monk", 3, "Choose a Monk subclass."),
        _asi(4, first=True),
        _f(
            "Slow Fall",
            4,
            "Reaction: reduce fall damage by five times your Monk level.",
        ),
        _f("Extra Attack", 5, "Attack twice when you take the Attack action."),
        _f(
            "Stunning Strike",
            5,
            "Once per turn on a hit, spend 1 Focus Point. The target makes a Con save or is "
            "Stunned until your next turn. On a success its Speed is halved and the next "
            "attack has Advantage.",
        ),
        _f(
            "Empowered Strikes",
            6,
            "Your Unarmed Strike can deal Force damage or its normal damage type.",
        ),
        _f(
            "Evasion",
            7,
            "On a successful Dexterity save you take no damage, and half on a failure. "
            "Does not work while Incapacitated.",
        ),
        _asi(8),
        _f(
            "Acrobatic Movement",
            9,
            "Without armor or a shield, move along vertical surfaces and across liquids on "
            "your turn without falling.",
        ),
        _f(
            "Heightened Focus",
            10,
            "Flurry of Blows makes three strikes. Patient Defense grants Temporary Hit "
            "Points. Step of the Wind can carry a willing creature along.",
        ),
        _f(
            "Self-Restoration",
            10,
            "At the end of each turn, remove Charmed, Frightened or Poisoned from yourself. "
            "Going without food and drink causes no Exhaustion.",
        ),
        _asi(12),
        _f(
            "Deflect Energy",
            13,
            "Deflect Attacks now works against attacks of any damage type.",
        ),
        SrdFeature(
            "Disciplined Survivor",
            14,
            "Proficiency in all saving throws. When you fail a save, spend 1 Focus Point to "
            "reroll it.",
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
            "Perfect Focus",
            15,
            "On Initiative, if you skip Uncanny Metabolism and have 3 or fewer Focus "
            "Points, regain points until you have 4.",
        ),
        _asi(16),
        _f(
            "Superior Defense",
            18,
            "At turn start, spend 3 Focus Points for 1 minute of Resistance to all damage "
            "except Force.",
        ),
        _epic_boon("Boon of Irresistible Offense"),
        _f(
            "Body and Mind",
            20,
            "Your Dexterity and Wisdom scores increase by 4, to a maximum of 25.",
            effects=(raise_score("dexterity", 4, 25), raise_score("wisdom", 4, 25)),
        ),
    ),
    subclasses=(
        SrdSubclass(
            name="Warrior of the Open Hand",
            description="Masters of unarmed combat who push and trip foes and use their "
            "own energy to protect themselves.",
            features=(
                _f(
                    "Open Hand Technique",
                    3,
                    "When Flurry of Blows hits, impose one effect: Addle (no Opportunity "
                    "Attacks), Push (Str save or pushed 15 feet) or Topple (Dex save or "
                    "Prone).",
                ),
                _f(
                    "Wholeness of Body",
                    6,
                    "Bonus Action: regain a Martial Arts die plus Wisdom modifier Hit "
                    "Points. Uses equal your Wisdom modifier (minimum 1) per Long Rest.",
                    uses_kind="ability",
                    uses_ability="wisdom",
                    recharge="long",
                ),
                _f(
                    "Fleet Step",
                    11,
                    "After a Bonus Action other than Step of the Wind, you can use Step of "
                    "the Wind right away.",
                ),
                _f(
                    "Quivering Palm",
                    17,
                    "Spend 4 Focus Points on an Unarmed Strike hit to start vibrations. "
                    "Later end them: the target makes a Con save or takes 10d12 Force "
                    "damage, half on a success.",
                ),
            ),
        ),
    ),
)

CLASSES = (DRUID, FIGHTER, MONK)

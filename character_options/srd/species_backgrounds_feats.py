"""SRD 5.2.1 species, backgrounds and feats.

Source: System Reference Document 5.2.1, Wizards of the Coast, licensed CC-BY-4.0.
PDF: https://media.dndbeyond.com/compendium-images/srd/5.2/SRD_CC_v5.2.1.pdf
Pages read: 83 (Character Backgrounds), 84-86 (Character Species) and 87-88 (Feats).
Descriptions are short plain summaries of that text.
"""

from character_options.srd import (
    SrdBackground,
    SrdFeat,
    SrdFeature,
    SrdOption,
    SrdSpecies,
    max_hp_per_level,
    raise_choice,
)


def _table(columns, *rows):
    return {
        "columns": list(columns),
        "rows": [{"level": r[0], "values": list(r[1:])} for r in rows],
    }


def _f(name, description, level=1, **kwargs):
    return SrdFeature(name=name, level=level, description=description, **kwargs)


def _origin(name, description, **kwargs):
    return SrdFeat(name, "origin", description, **kwargs)


def _boon(name, description, prerequisite="Level 19+", choose_from=()):
    effects = (raise_choice(1, choose_from=choose_from, cap=30),)
    return SrdFeat(name, "epic_boon", description, prerequisite, effects=effects)


def _style(name, description, effects=(), **kwargs):
    return SrdFeat(
        name, "fighting_style", description, "Fighting Style Feature", effects=effects, **kwargs
    )


def _dragon(name, damage):
    return SrdOption(
        name,
        f"{damage} damage.",
        effects=({"target": "resistance", "key": damage.lower(), "amount": "resistance"},),
    )


def _lineage(name, level1, level3, level5, effects=()):
    return SrdOption(
        name, f"Level 1: {level1} Level 3: {level3}. Level 5: {level5}.", effects=effects
    )


_LINEAGE_ABILITY = "Spellcasting ability is Intelligence, Wisdom or Charisma (your choice)."

SPECIES = (
    SrdSpecies(
        "Dragonborn",
        (
            _f(
                "Draconic Ancestry",
                "Choose a dragon kind. It sets the damage type of your Breath Weapon and "
                "Damage Resistance.",
                choice_kind="option",
                choice_count=1,
                options=(
                    _dragon("Black", "Acid"),
                    _dragon("Blue", "Lightning"),
                    _dragon("Brass", "Fire"),
                    _dragon("Bronze", "Lightning"),
                    _dragon("Copper", "Acid"),
                    _dragon("Gold", "Fire"),
                    _dragon("Green", "Poison"),
                    _dragon("Red", "Fire"),
                    _dragon("Silver", "Cold"),
                    _dragon("White", "Cold"),
                ),
            ),
            _f(
                "Breath Weapon",
                "Replace one Attack action attack with a 15-foot Cone or 30-foot Line. "
                "Dex save, DC 8 + Con modifier + Proficiency Bonus: 1d10 damage, half on a "
                "save. Damage becomes 2d10 at level 5, 3d10 at 11, 4d10 at 17. Uses equal "
                "Proficiency Bonus per Long Rest.",
                uses_kind="proficiency",
                recharge="long",
                level_table=_table(
                    ("Breath Weapon",),
                    (1, "1d10"),
                    (5, "2d10"),
                    (11, "3d10"),
                    (17, "4d10"),
                ),
            ),
            _f(
                "Damage Resistance",
                "You have Resistance to the damage type of your Draconic Ancestry.",
            ),
            _f("Darkvision", "You have Darkvision with a range of 60 feet."),
            _f(
                "Draconic Flight",
                "As a Bonus Action, sprout spectral wings for 10 minutes. You have a Fly "
                "Speed equal to your Speed. Once per Long Rest.",
                level=5,
                uses_kind="fixed",
                uses_count=1,
                recharge="long",
            ),
        ),
    ),
    SrdSpecies(
        "Dwarf",
        (
            _f("Darkvision", "You have Darkvision with a range of 120 feet."),
            _f(
                "Dwarven Resilience",
                "You have Resistance to Poison damage and Advantage on saves to avoid or end "
                "the Poisoned condition.",
                effects=({"target": "resistance", "key": "poison", "amount": "resistance"},),
            ),
            _f(
                "Dwarven Toughness",
                "Your Hit Point maximum increases by 1, and by 1 again each time you gain a level.",
                effects=(max_hp_per_level(1),),
            ),
            _f(
                "Stonecunning",
                "As a Bonus Action, gain Tremorsense 60 feet for 10 minutes while on or "
                "touching stone. Uses equal Proficiency Bonus per Long Rest.",
                uses_kind="proficiency",
                recharge="long",
            ),
        ),
    ),
    SrdSpecies(
        "Elf",
        (
            _f("Darkvision", "You have Darkvision with a range of 60 feet."),
            _f(
                "Elven Lineage",
                "Choose a lineage. You gain its level 1 benefit, and a spell at levels 3 "
                "and 5 that you can cast once per Long Rest without a slot. " + _LINEAGE_ABILITY,
                choice_kind="option",
                choice_count=1,
                options=(
                    _lineage(
                        "Drow",
                        "Darkvision range 120 feet; you know Dancing Lights.",
                        "Faerie Fire",
                        "Darkness",
                    ),
                    _lineage(
                        "High Elf",
                        "You know Prestidigitation and can swap it for a Wizard cantrip "
                        "after a Long Rest.",
                        "Detect Magic",
                        "Misty Step",
                    ),
                    _lineage(
                        "Wood Elf",
                        "Speed 35 feet; you know Druidcraft.",
                        "Longstrider",
                        "Pass without Trace",
                    ),
                ),
                recharge="long",
            ),
            _f(
                "Fey Ancestry",
                "You have Advantage on saves to avoid or end the Charmed condition.",
            ),
            _f(
                "Keen Senses",
                "You have proficiency in Insight, Perception or Survival.",
                choice_kind="skill",
                choice_count=1,
                choice_from=("insight", "perception", "survival"),
            ),
            _f(
                "Trance",
                "You don't need to sleep, and magic can't put you to sleep. You can finish "
                "a Long Rest in 4 hours of trancelike meditation.",
            ),
        ),
    ),
    SrdSpecies(
        "Gnome",
        (
            _f("Darkvision", "You have Darkvision with a range of 60 feet."),
            _f(
                "Gnomish Cunning",
                "You have Advantage on Intelligence, Wisdom and Charisma saving throws.",
            ),
            _f(
                "Gnomish Lineage",
                "Choose a lineage. " + _LINEAGE_ABILITY,
                choice_kind="option",
                choice_count=1,
                options=(
                    SrdOption(
                        "Forest Gnome",
                        "You know Minor Illusion. Speak with Animals is always prepared and "
                        "castable free a number of times equal to Proficiency Bonus per "
                        "Long Rest.",
                    ),
                    SrdOption(
                        "Rock Gnome",
                        "You know Mending and Prestidigitation. In 10 minutes you can make "
                        "a Tiny clockwork device (AC 5, 1 HP); you can keep three.",
                    ),
                ),
            ),
        ),
    ),
    SrdSpecies(
        "Goliath",
        (
            _f(
                "Giant Ancestry",
                "Choose a boon from your giant ancestors. Use it a number of times equal "
                "to Proficiency Bonus per Long Rest.",
                choice_kind="option",
                choice_count=1,
                options=(
                    SrdOption(
                        "Cloud's Jaunt",
                        "Cloud Giant. Bonus Action: teleport up to 30 feet to a space you can see.",
                    ),
                    SrdOption(
                        "Fire's Burn",
                        "Fire Giant. When you hit and deal damage, deal 1d10 extra Fire damage.",
                    ),
                    SrdOption(
                        "Frost's Chill",
                        "Frost Giant. When you hit and deal damage, deal 1d6 extra Cold "
                        "damage and reduce Speed by 10 feet until your next turn.",
                    ),
                    SrdOption(
                        "Hill's Tumble",
                        "Hill Giant. When you hit a Large or smaller creature, give it the "
                        "Prone condition.",
                    ),
                    SrdOption(
                        "Stone's Endurance",
                        "Stone Giant. Reaction when you take damage: roll 1d12 plus Con "
                        "modifier and reduce the damage by that total.",
                    ),
                    SrdOption(
                        "Storm's Thunder",
                        "Storm Giant. Reaction when a creature within 60 feet damages you: "
                        "deal 1d8 Thunder damage to it.",
                    ),
                ),
                uses_kind="proficiency",
                recharge="long",
                edition="2024",
            ),
            _f(
                "Large Form",
                "As a Bonus Action, become Large for 10 minutes: Advantage on Strength "
                "checks and Speed +10 feet. Once per Long Rest.",
                level=5,
                edition="2024",
                uses_kind="fixed",
                uses_count=1,
                recharge="long",
            ),
            _f(
                "Powerful Build",
                "You have Advantage on ability checks to end the Grappled condition. You "
                "count as one size larger for carrying capacity.",
                edition="2024",
            ),
        ),
        edition="",
    ),
    SrdSpecies(
        "Halfling",
        (
            _f(
                "Brave",
                "You have Advantage on saves to avoid or end the Frightened condition.",
            ),
            _f(
                "Halfling Nimbleness",
                "You can move through the space of a creature one size larger than you, "
                "but not stop there.",
            ),
            _f(
                "Luck",
                "When you roll a 1 on the d20 of a D20 Test, you can reroll and must use "
                "the new roll.",
            ),
            _f(
                "Naturally Stealthy",
                "You can Hide when obscured only by a creature at least one size larger than you.",
            ),
        ),
    ),
    SrdSpecies(
        "Human",
        (
            _f("Resourceful", "You gain Heroic Inspiration whenever you finish a Long Rest."),
            _f(
                "Skillful",
                "You gain proficiency in one skill of your choice.",
                choice_kind="skill",
                choice_count=1,
            ),
            _f(
                "Versatile",
                "You gain an Origin feat of your choice. Skilled is recommended.",
                choice_kind="feat",
                choice_count=1,
                choice_from=("origin",),
                recommended_pick="Skilled",
            ),
        ),
    ),
    SrdSpecies(
        "Orc",
        (
            _f(
                "Adrenaline Rush",
                "Take the Dash action as a Bonus Action and gain Temporary Hit Points "
                "equal to Proficiency Bonus. Uses equal Proficiency Bonus per Short or "
                "Long Rest.",
                uses_kind="proficiency",
                recharge="short_or_long",
            ),
            _f("Darkvision", "You have Darkvision with a range of 120 feet."),
            _f(
                "Relentless Endurance",
                "When reduced to 0 Hit Points but not killed, drop to 1 Hit Point "
                "instead. Once per Long Rest.",
                uses_kind="fixed",
                uses_count=1,
                recharge="long",
            ),
        ),
    ),
    SrdSpecies(
        "Tiefling",
        (
            _f("Darkvision", "You have Darkvision with a range of 60 feet."),
            _f(
                "Fiendish Legacy",
                "Choose a legacy. You gain its level 1 benefit, and a spell at levels 3 "
                "and 5 that you can cast once per Long Rest without a slot. " + _LINEAGE_ABILITY,
                choice_kind="option",
                choice_count=1,
                options=(
                    _lineage(
                        "Abyssal",
                        "Resistance to Poison damage; you know Poison Spray.",
                        "Ray of Sickness",
                        "Hold Person",
                        effects=(
                            {"target": "resistance", "key": "poison", "amount": "resistance"},
                        ),
                    ),
                    _lineage(
                        "Chthonic",
                        "Resistance to Necrotic damage; you know Chill Touch.",
                        "False Life",
                        "Ray of Enfeeblement",
                        effects=(
                            {"target": "resistance", "key": "necrotic", "amount": "resistance"},
                        ),
                    ),
                    _lineage(
                        "Infernal",
                        "Resistance to Fire damage; you know Fire Bolt.",
                        "Hellish Rebuke",
                        "Darkness",
                        effects=({"target": "resistance", "key": "fire", "amount": "resistance"},),
                    ),
                ),
                recharge="long",
            ),
            _f(
                "Otherworldly Presence",
                "You know Thaumaturgy. It uses the spellcasting ability of your Fiendish Legacy.",
            ),
        ),
    ),
)

_ABILITY_RULE = "Increase one by 2 and another by 1, or all three by 1 (max 20)."


def _background(name, abilities, feat, skills, tool, equipment, **tool_fields):
    return SrdBackground(
        name,
        (
            _f(
                "Ability Scores",
                f"{abilities}. {_ABILITY_RULE}",
                effects=(
                    raise_choice(
                        3,
                        choose_from=[a.lower() for a in abilities.split(", ")],
                        same_max=2,
                        cap=20,
                    ),
                ),
            ),
            _f("Feat", feat),
            _f(
                "Skill Proficiencies",
                "You have proficiency in " + " and ".join(s[1] for s in skills) + ".",
                grants_skills=tuple(s[0] for s in skills),
            ),
            _f("Tool Proficiency", tool, **tool_fields),
            _f("Equipment", equipment),
        ),
    )


BACKGROUNDS = (
    _background(
        "Acolyte",
        "Intelligence, Wisdom, Charisma",
        "Magic Initiate (Cleric)",
        (("insight", "Insight"), ("religion", "Religion")),
        "Calligrapher's Supplies",
        "Choose A or B. (A) Calligrapher's Supplies, Book (prayers), Holy Symbol, "
        "Parchment (10 sheets), Robe, 8 GP; or (B) 50 GP.",
        grants_tools=("calligraphers_supplies",),
    ),
    _background(
        "Criminal",
        "Dexterity, Constitution, Intelligence",
        "Alert",
        (("sleight_of_hand", "Sleight of Hand"), ("stealth", "Stealth")),
        "Thieves' Tools",
        "Choose A or B. (A) 2 Daggers, Thieves' Tools, Crowbar, 2 Pouches, Traveler's "
        "Clothes, 16 GP; or (B) 50 GP.",
        grants_tools=("thieves_tools",),
    ),
    _background(
        "Sage",
        "Constitution, Intelligence, Wisdom",
        "Magic Initiate (Wizard)",
        (("arcana", "Arcana"), ("history", "History")),
        "Calligrapher's Supplies",
        "Choose A or B. (A) Quarterstaff, Calligrapher's Supplies, Book (history), "
        "Parchment (8 sheets), Robe, 8 GP; or (B) 50 GP.",
        grants_tools=("calligraphers_supplies",),
    ),
    _background(
        "Soldier",
        "Strength, Dexterity, Constitution",
        "Savage Attacker",
        (("athletics", "Athletics"), ("intimidation", "Intimidation")),
        "Choose one kind of Gaming Set.",
        "Choose A or B. (A) Spear, Shortbow, 20 Arrows, Gaming Set (same as above), "
        "Healer's Kit, Quiver, Traveler's Clothes, 14 GP; or (B) 50 GP.",
        choice_kind="tool",
        choice_count=1,
        choice_from=("dice_set", "dragonchess_set", "playing_card_set", "three_dragon_ante_set"),
    ),
)

FEATS = (
    _origin(
        "Alert",
        "Add your Proficiency Bonus to Initiative rolls. After rolling Initiative, you "
        "can swap it with a willing ally's.",
        effects=({"target": "initiative", "amount": "proficiency"},),
        plain_line="You act sooner in a fight, and you can trade turn order with an ally.",
        rule_label="Proficiency bonus to Initiative",
    ),
    _origin(
        "Magic Initiate",
        "Learn two cantrips and one level 1 spell from the Cleric, Druid or Wizard list. "
        "Cast the spell once per Long Rest free. Choose a different list each time you "
        "take it.",
        repeatable=True,
        plain_line="You learn a little magic from one class list.",
        rule_label="Two cantrips and a spell",
    ),
    _origin(
        "Savage Attacker",
        "Once per turn when you hit with a weapon, roll its damage dice twice and use either roll.",
        plain_line="Once each turn, you roll weapon damage twice and keep the better roll.",
        rule_label="Roll weapon damage twice",
    ),
    _origin(
        "Skilled",
        "You gain proficiency in any combination of three skills or tools of your choice.",
        repeatable=True,
        effects=(
            {
                "target": "skill",
                "key": "choice",
                "choose": {"count": 3, "from": [], "same_max": 1},
                "amount": "proficient",
            },
        ),
        plain_line="You become trained in three skills or tools that you choose.",
        rule_label="Three skills or tools",
    ),
    SrdFeat(
        "Ability Score Improvement",
        "general",
        "Increase one ability score by 2, or two ability scores by 1. It can't raise a "
        "score above 20.",
        "Level 4+",
        True,
        effects=(raise_choice(2, same_max=2, cap=20),),
    ),
    SrdFeat(
        "Grappler",
        "general",
        "Increase Strength or Dexterity by 1 (max 20). Use Damage and Grapple on one "
        "Unarmed Strike per turn. Advantage against creatures you Grapple.",
        "Level 4+, Strength or Dexterity 13+",
        effects=(raise_choice(1, choose_from=("strength", "dexterity"), cap=20),),
    ),
    _style(
        "Archery",
        "You gain a +2 bonus to attack rolls with Ranged weapons.",
        plain_line="You hit more often with bows and other ranged weapons.",
        rule_label="+2 to ranged attacks",
        effects=({"target": "attack", "key": "ranged", "amount": "fixed", "value": 2},),
    ),
    _style(
        "Defense",
        "While wearing Light, Medium or Heavy armor, you gain a +1 bonus to Armor Class.",
        effects=({"target": "ac", "amount": "fixed", "value": 1, "condition": "armor"},),
        plain_line="You are harder to hit while you wear armor.",
        rule_label="+1 Armor Class",
    ),
    _style(
        "Great Weapon Fighting",
        "When you roll damage with a two-handed Melee weapon that is Two-Handed or "
        "Versatile, treat a 1 or 2 on a damage die as a 3.",
        plain_line="Your big two-handed weapons deal steadier damage.",
        rule_label="Low damage rolls become 3",
    ),
    _style(
        "Two-Weapon Fighting",
        "When you make an extra attack with a Light weapon, add your ability modifier to "
        "its damage.",
        plain_line="Your second weapon hits as hard as your first.",
        rule_label="Modifier on off-hand damage",
    ),
    _boon(
        "Boon of Combat Prowess",
        "Increase one ability score by 1 (max 30). When you miss with an attack roll, "
        "you can hit instead, once per turn start.",
    ),
    _boon(
        "Boon of Dimensional Travel",
        "Increase one ability score by 1 (max 30). After the Attack or Magic action, "
        "teleport up to 30 feet.",
    ),
    _boon(
        "Boon of Fate",
        "Increase one ability score by 1 (max 30). Add or subtract 2d4 on a D20 Test of "
        "you or a creature within 60 feet.",
    ),
    _boon(
        "Boon of Irresistible Offense",
        "Increase Strength or Dexterity by 1 (max 30). Your physical damage ignores "
        "Resistance, and a natural 20 adds extra damage.",
        choose_from=("strength", "dexterity"),
    ),
    _boon(
        "Boon of Spell Recall",
        "Increase Intelligence, Wisdom or Charisma by 1 (max 30). When you cast with a "
        "level 1-4 slot, roll 1d4; if it matches the slot level, the slot is not spent.",
        "Level 19+, Spellcasting Feature",
        ("intelligence", "wisdom", "charisma"),
    ),
    _boon(
        "Boon of the Night Spirit",
        "Increase one ability score by 1 (max 30). In Dim Light or Darkness, turn "
        "Invisible and gain Resistance to all damage except Psychic and Radiant.",
    ),
    _boon(
        "Boon of Truesight",
        "Increase one ability score by 1 (max 30). You have Truesight with a range of 60 feet.",
    ),
)

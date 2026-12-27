"""SRD 5.1 species, Acolyte background and Grappler feat (2014 rules).

Source: System Reference Document 5.1 ("SRD 5.1") by Wizards of the Coast LLC,
https://media.dndbeyond.com/compendium-images/srd/5.1/SRD_CC_v5.1.pdf (linked from
https://www.dndbeyond.com/srd). Pages read: 3-7 (Races), 60-61 (Acolyte),
75 (Grappler) and 9 (Ability Score Improvement).

This work includes material from the System Reference Document 5.1 ("SRD 5.1") by Wizards of
the Coast LLC, available at https://dnd.wizards.com/resources/systems-reference-document.
The SRD 5.1 is licensed under the Creative Commons Attribution 4.0 International License
(CC-BY-4.0), available at https://creativecommons.org/licenses/by/4.0/legalcode.

Descriptions are short plain summaries. Subrace traits are plain features with the subrace in
brackets. Half-Elf and Half-Orc are tagged for both editions (edition ""), but their Ability Score
Increase is 2014 only, because a 2024 character takes ability scores from the background.
The Age, Alignment and Size entries are skipped, except Size for the Small species.
"""

from character_options.srd import (
    SrdBackground,
    SrdFeat,
    SrdFeature,
    SrdOption,
    SrdSpecies,
    max_hp_per_level,
    raise_choice,
    raise_score,
)

EDITION = "2014"
_ABILITIES = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")


def _table(columns, *rows):
    return {
        "columns": list(columns),
        "rows": [{"level": r[0], "values": list(r[1:])} for r in rows],
    }


def _f(name, description, **kwargs):
    return SrdFeature(name=name, level=1, description=description, **kwargs)


def _train(*keys):
    return tuple({"target": "weapon_training", "key": key, "amount": "proficient"} for key in keys)


def _asi(text, subrace="", **kwargs):
    name = f"Ability Score Increase ({subrace})" if subrace else "Ability Score Increase"
    return _f(name, text, **kwargs)


def _speed(feet, extra=""):
    return _f("Speed", f"Your base walking speed is {feet} feet.{extra}")


def _languages(text):
    return _f("Languages", f"You can speak, read and write {text}.")


_DARKVISION = _f(
    "Darkvision",
    "You see in dim light within 60 feet as if it were bright light, and in darkness as if "
    "it were dim light. You can't discern color in darkness.",
)
_FEY_ANCESTRY = _f(
    "Fey Ancestry",
    "You have advantage on saving throws against being charmed, and magic can't put you to sleep.",
)
_SMALL = _f("Size", "Your size is Small.")


def _dragon(name, damage, breath):
    return SrdOption(
        name,
        f"{damage} damage. Breath Weapon: {breath}.",
        effects=({"target": "resistance", "key": damage.lower(), "amount": "resistance"},),
    )


_LINE = "5 by 30 ft. line (Dex save)"

SPECIES = (
    SrdSpecies(
        "Dwarf",
        (
            _asi(
                "Your Constitution score increases by 2.", effects=(raise_score("constitution", 2),)
            ),
            _speed(25, " Heavy armor does not reduce your speed."),
            _DARKVISION,
            _f(
                "Dwarven Resilience",
                "You have advantage on saving throws against poison and resistance to poison "
                "damage.",
                effects=({"target": "resistance", "key": "poison", "amount": "resistance"},),
            ),
            _f(
                "Dwarven Combat Training",
                "You have proficiency with the battleaxe, handaxe, light hammer and warhammer.",
                effects=_train("battleaxe", "handaxe", "light_hammer", "warhammer"),
            ),
            _f(
                "Tool Proficiency",
                "You gain proficiency with one set of artisan's tools of your choice: smith's "
                "tools, brewer's supplies or mason's tools.",
            ),
            _f(
                "Stonecunning",
                "On an Intelligence (History) check about the origin of stonework, you are "
                "proficient in History and add double your proficiency bonus.",
            ),
            _languages("Common and Dwarvish"),
            _asi(
                "Your Wisdom score increases by 1.",
                "Hill Dwarf",
                effects=(raise_score("wisdom", 1),),
            ),
            _f(
                "Dwarven Toughness (Hill Dwarf)",
                "Your hit point maximum increases by 1, and by 1 more each time you gain a level.",
                effects=(max_hp_per_level(1),),
            ),
        ),
    ),
    SrdSpecies(
        "Elf",
        (
            _asi("Your Dexterity score increases by 2.", effects=(raise_score("dexterity", 2),)),
            _speed(30),
            _DARKVISION,
            _f(
                "Keen Senses",
                "You have proficiency in the Perception skill.",
                grants_skills=("perception",),
            ),
            _FEY_ANCESTRY,
            _f(
                "Trance",
                "You don't sleep. You meditate semiconsciously for 4 hours a day and gain the "
                "benefit of 8 hours of sleep.",
            ),
            _languages("Common and Elvish"),
            _asi(
                "Your Intelligence score increases by 1.",
                "High Elf",
                effects=(raise_score("intelligence", 1),),
            ),
            _f(
                "Elf Weapon Training (High Elf)",
                "You have proficiency with the longsword, shortsword, shortbow and longbow.",
                effects=_train("longsword", "shortsword", "shortbow", "longbow"),
            ),
            _f(
                "Cantrip (High Elf)",
                "You know one cantrip of your choice from the wizard spell list. "
                "Intelligence is your spellcasting ability for it.",
            ),
            _f(
                "Extra Language (High Elf)",
                "You can speak, read and write one extra language of your choice.",
            ),
        ),
    ),
    SrdSpecies(
        "Halfling",
        (
            _asi("Your Dexterity score increases by 2.", effects=(raise_score("dexterity", 2),)),
            _SMALL,
            _speed(25),
            _f(
                "Lucky",
                "When you roll a 1 on the d20 for an attack roll, ability check or saving "
                "throw, you can reroll the die and must use the new roll.",
            ),
            _f("Brave", "You have advantage on saving throws against being frightened."),
            _f(
                "Halfling Nimbleness",
                "You can move through the space of any creature that is larger than you.",
            ),
            _languages("Common and Halfling"),
            _asi(
                "Your Charisma score increases by 1.",
                "Lightfoot Halfling",
                effects=(raise_score("charisma", 1),),
            ),
            _f(
                "Naturally Stealthy (Lightfoot Halfling)",
                "You can try to hide even when only a creature at least one size larger than "
                "you obscures you.",
            ),
        ),
    ),
    SrdSpecies(
        "Human",
        (
            _asi(
                "Your ability scores each increase by 1.",
                effects=tuple(raise_score(a, 1) for a in _ABILITIES),
            ),
            _speed(30),
            _languages("Common and one extra language of your choice"),
        ),
    ),
    SrdSpecies(
        "Dragonborn",
        (
            _asi(
                "Your Strength score increases by 2, and your Charisma score by 1.",
                effects=(raise_score("strength", 2), raise_score("charisma", 1)),
            ),
            _speed(30),
            _f(
                "Draconic Ancestry",
                "Choose a dragon type. It sets the damage type and shape of your Breath Weapon "
                "and your Damage Resistance.",
                choice_kind="option",
                choice_count=1,
                options=(
                    _dragon("Black", "Acid", _LINE),
                    _dragon("Blue", "Lightning", _LINE),
                    _dragon("Brass", "Fire", _LINE),
                    _dragon("Bronze", "Lightning", _LINE),
                    _dragon("Copper", "Acid", _LINE),
                    _dragon("Gold", "Fire", "15 ft. cone (Dex save)"),
                    _dragon("Green", "Poison", "15 ft. cone (Con save)"),
                    _dragon("Red", "Fire", "15 ft. cone (Dex save)"),
                    _dragon("Silver", "Cold", "15 ft. cone (Con save)"),
                    _dragon("White", "Cold", "15 ft. cone (Con save)"),
                ),
            ),
            _f(
                "Breath Weapon",
                "Use your action to exhale. Each creature in the area makes the saving throw "
                "for your ancestry, DC 8 + Con modifier + proficiency bonus. It takes 2d6 "
                "damage, or half on a save. Damage is 3d6 at 6th level, 4d6 at 11th and 5d6 "
                "at 16th. Recharges on a short or long rest.",
                uses_kind="fixed",
                uses_count=1,
                recharge="short_or_long",
                level_table=_table(
                    ["Damage"],
                    (1, "2d6"),
                    (6, "3d6"),
                    (11, "4d6"),
                    (16, "5d6"),
                ),
            ),
            _f(
                "Damage Resistance",
                "You have resistance to the damage type of your draconic ancestry.",
            ),
            _languages("Common and Draconic"),
        ),
    ),
    SrdSpecies(
        "Gnome",
        (
            _asi(
                "Your Intelligence score increases by 2.", effects=(raise_score("intelligence", 2),)
            ),
            _SMALL,
            _speed(25),
            _DARKVISION,
            _f(
                "Gnome Cunning",
                "You have advantage on Intelligence, Wisdom and Charisma saving throws "
                "against magic.",
            ),
            _languages("Common and Gnomish"),
            _asi(
                "Your Constitution score increases by 1.",
                "Rock Gnome",
                effects=(raise_score("constitution", 1),),
            ),
            _f(
                "Artificer's Lore (Rock Gnome)",
                "On an Intelligence (History) check about magic items, alchemical objects or "
                "technological devices, add twice your proficiency bonus.",
            ),
            _f(
                "Tinker (Rock Gnome)",
                "You have proficiency with tinker's tools. With 1 hour and 10 gp of materials "
                "you can build a Tiny clockwork device (AC 5, 1 hp): a Clockwork Toy, Fire "
                "Starter or Music Box. It lasts 24 hours. You can keep up to three.",
            ),
        ),
    ),
    SrdSpecies(
        "Half-Elf",
        (
            _asi(
                "Your Charisma score increases by 2, and two other scores of your choice by 1.",
                edition="2014",
                effects=(
                    raise_score("charisma", 2),
                    raise_choice(
                        2,
                        choose_from=(
                            "strength",
                            "dexterity",
                            "constitution",
                            "intelligence",
                            "wisdom",
                        ),
                    ),
                ),
            ),
            _speed(30),
            _DARKVISION,
            _FEY_ANCESTRY,
            _f(
                "Skill Versatility",
                "You gain proficiency in two skills of your choice.",
                choice_kind="skill",
                choice_count=2,
                choice_from=(),
            ),
            _languages("Common, Elvish and one extra language of your choice"),
        ),
        edition="",
    ),
    SrdSpecies(
        "Half-Orc",
        (
            _asi(
                "Your Strength score increases by 2, and your Constitution score by 1.",
                edition="2014",
                effects=(raise_score("strength", 2), raise_score("constitution", 1)),
            ),
            _speed(30),
            _DARKVISION,
            _f(
                "Menacing",
                "You have proficiency in the Intimidation skill.",
                grants_skills=("intimidation",),
            ),
            _f(
                "Relentless Endurance",
                "When you drop to 0 hit points but are not killed outright, you can drop to 1 "
                "hit point instead. Once per long rest.",
                uses_kind="fixed",
                uses_count=1,
                recharge="long",
            ),
            _f(
                "Savage Attacks",
                "When you score a critical hit with a melee weapon attack, roll one of the "
                "weapon's damage dice one extra time and add it to the damage.",
            ),
            _languages("Common and Orc"),
        ),
        edition="",
    ),
    SrdSpecies(
        "Tiefling",
        (
            _asi(
                "Your Intelligence score increases by 1, and your Charisma score by 2.",
                effects=(raise_score("intelligence", 1), raise_score("charisma", 2)),
            ),
            _speed(30),
            _DARKVISION,
            _f(
                "Hellish Resistance",
                "You have resistance to fire damage.",
                effects=({"target": "resistance", "key": "fire", "amount": "resistance"},),
            ),
            _f(
                "Infernal Legacy",
                "You know the thaumaturgy cantrip. At 3rd level you can cast hellish rebuke "
                "as a 2nd-level spell, and at 5th level darkness, each once per long rest. "
                "Charisma is your spellcasting ability.",
                recharge="long",
            ),
            _languages("Common and Infernal"),
        ),
    ),
)

BACKGROUNDS = (
    SrdBackground(
        "Acolyte",
        (
            _f(
                "Skill Proficiencies",
                "You have proficiency in Insight and Religion.",
                grants_skills=("insight", "religion"),
            ),
            _f("Languages", "You know two languages of your choice."),
            _f(
                "Equipment",
                "A holy symbol, a prayer book or prayer wheel, 5 sticks of incense, "
                "vestments, a set of common clothes and a pouch with 15 gp.",
            ),
            _f(
                "Shelter of the Faithful",
                "You and your companions can expect free healing and care at a temple or "
                "shrine of your faith, if you supply material components. Those who share your "
                "faith support you at a modest lifestyle. You may have a residence at a "
                "temple and can ask its priests for non-hazardous help.",
            ),
        ),
    ),
)

FEATS = (
    SrdFeat(
        "Grappler",
        "general",
        "You have advantage on attack rolls against a creature you are grappling. You can use "
        "your action to try to pin it with another grapple check. If you succeed, you and the "
        "creature are both restrained until the grapple ends.",
        "Strength 13 or higher",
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
)

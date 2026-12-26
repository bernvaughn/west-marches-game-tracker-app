"""SRD 5.1 data: "Multiclass <Class> Traits" for each class (2014 rules).

Source: System Reference Document 5.1 ("SRD 5.1") by Wizards of the Coast LLC,
https://media.dndbeyond.com/compendium-images/srd/5.1/SRD_CC_v5.1.pdf (linked from
https://www.dndbeyond.com/srd). Pages read: 56 (Multiclassing Prerequisites table) and 57
(Multiclassing Proficiencies table), plus the class skill lists on pages 8-52.

This work includes material from the System Reference Document 5.1 ("SRD 5.1") by Wizards of
the Coast LLC, available at https://dnd.wizards.com/resources/systems-reference-document.
The SRD 5.1 is licensed under the Creative Commons Attribution 4.0 International License
(CC-BY-4.0), available at https://creativecommons.org/licenses/by/4.0/legalcode.

Each feature is a short summary. An added class gives no saving throws, so none are granted.
"""

from character_options.srd import SrdClass, SrdFeature

EDITION = "2014"

_FEATURES = " You gain the class's features for that level, but not its starting equipment."
_SLOTS = " See the multiclassing rules for spell slots."
_SKILL = {"choice_kind": "skill", "choice_count": 1}

_RANGER_SKILLS = (
    "animal_handling",
    "athletics",
    "insight",
    "investigation",
    "nature",
    "perception",
    "stealth",
    "survival",
)
_ROGUE_SKILLS = (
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
)


def _train(*keys):
    return tuple({"target": "weapon_training", "key": key, "amount": "proficient"} for key in keys)


def _armor(*keys):
    return tuple({"target": "armor_training", "key": key, "amount": "proficient"} for key in keys)


def _multiclass(cls, minimum, gained, tail=_FEATURES, effects=(), **choice):
    text = f"Needs {minimum}. You gain proficiency with {gained}." + tail
    return SrdClass(
        name=cls,
        features=(
            SrdFeature(
                f"Multiclass {cls} Traits", 1, text, class_role="added", effects=effects, **choice
            ),
        ),
    )


CLASSES = (
    _multiclass(
        "Barbarian",
        "Strength 13",
        "shields, simple weapons and martial weapons",
        effects=_train("simple", "martial") + _armor("shield"),
    ),
    _multiclass(
        "Bard",
        "Charisma 13",
        "light armor, one skill of your choice and one musical instrument of your choice",
        _FEATURES + _SLOTS,
        **_SKILL,
        effects=_armor("light"),
    ),
    _multiclass(
        "Cleric",
        "Wisdom 13",
        "light armor, medium armor and shields",
        _FEATURES + _SLOTS,
        effects=_armor("light", "medium", "shield"),
    ),
    _multiclass(
        "Druid",
        "Wisdom 13",
        "light armor, medium armor and shields (druids do not use metal armor or shields)",
        _FEATURES + _SLOTS,
        effects=_armor("light", "medium", "shield"),
    ),
    _multiclass(
        "Fighter",
        "Strength 13 or Dexterity 13",
        "light armor, medium armor, shields, simple weapons and martial weapons",
        effects=_train("simple", "martial") + _armor("light", "medium", "shield"),
    ),
    _multiclass(
        "Monk",
        "Dexterity 13 and Wisdom 13",
        "simple weapons and shortswords",
        effects=_train("simple", "shortsword"),
    ),
    _multiclass(
        "Paladin",
        "Strength 13 and Charisma 13",
        "light armor, medium armor, shields, simple weapons and martial weapons",
        _FEATURES + _SLOTS,
        effects=_train("simple", "martial") + _armor("light", "medium", "shield"),
    ),
    _multiclass(
        "Ranger",
        "Dexterity 13 and Wisdom 13",
        "light armor, medium armor, shields, simple weapons, martial weapons and one skill "
        "from the Ranger skill list",
        _FEATURES + _SLOTS,
        effects=_train("simple", "martial") + _armor("light", "medium", "shield"),
        choice_from=_RANGER_SKILLS,
        **_SKILL,
    ),
    _multiclass(
        "Rogue",
        "Dexterity 13",
        "light armor, one skill from the Rogue skill list and thieves' tools",
        choice_from=_ROGUE_SKILLS,
        **_SKILL,
        effects=_armor("light"),
    ),
    SrdClass(
        name="Sorcerer",
        features=(
            SrdFeature(
                "Multiclass Sorcerer Traits",
                1,
                "Needs Charisma 13. You gain no extra proficiencies." + _FEATURES + _SLOTS,
                class_role="added",
            ),
        ),
    ),
    _multiclass(
        "Warlock",
        "Charisma 13",
        "light armor and simple weapons",
        _FEATURES + _SLOTS,
        effects=_train("simple") + _armor("light"),
    ),
    SrdClass(
        name="Wizard",
        features=(
            SrdFeature(
                "Multiclass Wizard Traits",
                1,
                "Needs Intelligence 13. You gain no extra proficiencies." + _FEATURES + _SLOTS,
                class_role="added",
            ),
        ),
    ),
)

"""SRD 5.2.1 data: "Multiclass <Class> Traits" for each class.

Source: System Reference Document 5.2.1 ("SRD 5.2.1") by Wizards of the Coast LLC,
https://media.dndbeyond.com/compendium-images/srd/5.2/SRD_CC_v5.2.1.pdf (linked from
https://www.dndbeyond.com/srd). Pages read: the "As a Multiclass Character" box on the first
page of each class, pages 28-77 (Barbarian 28, Bard 31, Cleric 36, Druid 41, Fighter 47,
Monk 49, Paladin 53, Ranger 57, Rogue 61, Sorcerer 64, Warlock 70, Wizard 77).

This work includes material from the System Reference Document 5.2.1 ("SRD 5.2.1") by
Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is
licensed under the Creative Commons Attribution 4.0 International License (CC-BY-4.0),
available at https://creativecommons.org/licenses/by/4.0/legalcode.

Each feature is a short summary. An added class gives no saving throws, so none are granted.
"""

from character_options.srd import SrdClass, SrdFeature
from character_options.srd.classes_paladin_ranger_rogue import RANGER, ROGUE

_FEATURES = "Gain the level 1 features of the class."
_SLOTS = " See the multiclassing rules for spell slots."


def _core_skills(srd_class):
    return next(f for f in srd_class.features if f.name.startswith("Core ")).choice_from


def _armor(*keys):
    return tuple({"target": "armor_training", "key": key, "amount": "proficient"} for key in keys)


def _train(*keys):
    return tuple({"target": "weapon_training", "key": key, "amount": "proficient"} for key in keys)


def _multiclass(cls, text, effects=(), **choice):
    return SrdClass(
        name=cls,
        features=(
            SrdFeature(
                f"Multiclass {cls} Traits", 1, text, class_role="added", effects=effects, **choice
            ),
        ),
    )


_SKILL = {"choice_kind": "skill", "choice_count": 1}

CLASSES = (
    _multiclass(
        "Barbarian",
        "Gain the Hit Point Die, Martial weapons proficiency and Shields training. " + _FEATURES,
        effects=_train("martial") + _armor("shield"),
    ),
    _multiclass(
        "Bard",
        "Gain the Hit Point Die, proficiency in one skill of your choice, one Musical "
        "Instrument of your choice and Light armor training. " + _FEATURES + _SLOTS,
        effects=_armor("light"),
        **_SKILL,
    ),
    _multiclass(
        "Cleric",
        "Gain the Hit Point Die and Light armor, Medium armor and Shields training. "
        + _FEATURES
        + _SLOTS,
        effects=_armor("light", "medium", "shield"),
    ),
    _multiclass(
        "Druid",
        "Gain the Hit Point Die and Light armor and Shields training. " + _FEATURES + _SLOTS,
        effects=_armor("light", "shield"),
    ),
    _multiclass(
        "Fighter",
        "Gain the Hit Point Die, Martial weapons proficiency and Light armor, Medium armor and "
        "Shields training. " + _FEATURES,
        effects=_train("martial") + _armor("light", "medium", "shield"),
    ),
    _multiclass("Monk", "Gain the Hit Point Die. " + _FEATURES),
    _multiclass(
        "Paladin",
        "Gain the Hit Point Die, Martial weapons proficiency and Light armor, Medium armor and "
        "Shields training. " + _FEATURES + _SLOTS,
        effects=_train("martial") + _armor("light", "medium", "shield"),
    ),
    _multiclass(
        "Ranger",
        "Gain the Hit Point Die, Martial weapons proficiency, one skill from the Ranger skill "
        "list and Light armor, Medium armor and Shields training. " + _FEATURES + _SLOTS,
        effects=_train("martial") + _armor("light", "medium", "shield"),
        choice_from=_core_skills(RANGER),
        **_SKILL,
    ),
    _multiclass(
        "Rogue",
        "Gain the Hit Point Die, one skill from the Rogue skill list, Thieves' Tools "
        "proficiency and Light armor training. " + _FEATURES,
        effects=_armor("light"),
        choice_from=_core_skills(ROGUE),
        **_SKILL,
    ),
    _multiclass("Sorcerer", "Gain the Hit Point Die. " + _FEATURES + _SLOTS),
    _multiclass(
        "Warlock",
        "Gain the Hit Point Die and Light armor training. " + _FEATURES + _SLOTS,
        effects=_armor("light"),
    ),
    _multiclass("Wizard", "Gain the Hit Point Die. " + _FEATURES + _SLOTS),
)

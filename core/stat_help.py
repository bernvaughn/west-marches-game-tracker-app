"""One plain sentence for each character stat.

The ``{% explain "<key>" %}`` tag reads this dict. The character sheet, the builder and the
play tracker (E2 to E4) use it. Each value is ``(label, sentence)``. A sentence has 20 words
or fewer and spells out the short name.
"""

STAT_HELP: dict[str, tuple[str, str]] = {
    "xp": ("XP", "Experience points. You earn them on quests. Enough of them make you level up."),
    "level": (
        "Level",
        "Your character's rank. A higher level means more power and more hit points.",
    ),
    "ac": ("AC", "Armor Class. An attack must roll this number or higher to hit you."),
    "hp": ("HP", "Hit points. Damage lowers them. At zero you fall unconscious."),
    "ability_score": (
        "Ability score",
        "A number for how strong, quick, tough, smart, wise or charming you are.",
    ),
    "ability_modifier": (
        "Ability modifier",
        "The bonus or penalty an ability score adds to your rolls.",
    ),
    "saving_throw": (
        "Saving throw",
        "A roll to dodge or resist a danger, such as a trap, spell or poison.",
    ),
    "skill": (
        "Skill",
        "Something you can be good at, such as sneaking. Add the bonus to your roll.",
    ),
    "proficiency_bonus": (
        "Proficiency bonus",
        "A bonus you add to rolls for things you are trained in. It grows with level.",
    ),
    "initiative": ("Initiative", "Your roll to decide who acts first in a fight."),
    "passive_perception": (
        "Passive Perception",
        "How well you notice things without trying. Hidden dangers must beat this number.",
    ),
    "speed": ("Speed", "How many feet you can walk in one turn."),
    "carrying_capacity": (
        "Carrying capacity",
        "The most weight you can carry before you slow down.",
    ),
}

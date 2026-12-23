"""Plain lines and rule labels for skills and weapon masteries.

Each dict maps a key to ``(plain line, rule label)``. The key is a skill key from
``rules.SKILLS`` or a mastery key from ``weapons.MASTERIES``.
"""

SKILL_LINES = {
    "acrobatics": (
        "You keep your balance, tumble and land on your feet when things get shaky.",
        "Dexterity skill",
    ),
    "animal_handling": (
        "You calm, guide and read the mood of animals.",
        "Wisdom skill",
    ),
    "arcana": (
        "You know about magic, spells and magical things.",
        "Intelligence skill",
    ),
    "athletics": (
        "You climb, jump, swim and wrestle with raw strength.",
        "Strength skill",
    ),
    "deception": (
        "You can lie, bluff and hide the truth convincingly.",
        "Charisma skill",
    ),
    "history": (
        "You remember past events, old kingdoms, wars and famous people.",
        "Intelligence skill",
    ),
    "insight": (
        "You can tell what people feel and when they are lying.",
        "Wisdom skill",
    ),
    "intimidation": (
        "You scare people into doing what you want.",
        "Charisma skill",
    ),
    "investigation": (
        "You search for clues and work out how things fit together.",
        "Intelligence skill",
    ),
    "medicine": (
        "You treat wounds, steady the dying and spot illness.",
        "Wisdom skill",
    ),
    "nature": (
        "You know about plants, animals, weather and the land.",
        "Intelligence skill",
    ),
    "perception": (
        "You notice things around you, such as hidden foes, sounds and traps.",
        "Wisdom skill",
    ),
    "performance": (
        "You entertain a crowd with music, dance, acting or stories.",
        "Charisma skill",
    ),
    "persuasion": (
        "You win people over with kind words and good reasons.",
        "Charisma skill",
    ),
    "religion": (
        "You know about gods, holy rites and religious groups.",
        "Intelligence skill",
    ),
    "sleight_of_hand": (
        "You pick pockets, palm small things and do quick hand tricks.",
        "Dexterity skill",
    ),
    "stealth": (
        "You are good at hiding and moving without a sound.",
        "Dexterity skill",
    ),
    "survival": (
        "You track creatures, find your way and live off the land.",
        "Wisdom skill",
    ),
}

MASTERY_LINES = {
    "cleave": (
        "When you hit with a melee attack, you can also swing at a second enemy next to it.",
        "Cleave: hit a second foe",
    ),
    "graze": (
        "Even when your attack misses, you still deal a little damage to the target.",
        "Graze: damage on a miss",
    ),
    "nick": (
        "You can make the extra attack of a light weapon without using your bonus action.",
        "Nick: free extra light attack",
    ),
    "push": (
        "When you hit, you can shove the target up to 10 feet away from you.",
        "Push: move target 10 feet",
    ),
    "sap": (
        "When you hit, the target has a harder time hitting on its next attack.",
        "Sap: target has disadvantage",
    ),
    "slow": (
        "When you hit and deal damage, the target moves 10 feet slower until your next turn.",
        "Slow: Speed drops 10 feet",
    ),
    "topple": (
        "When you hit, the target must make a saving throw or fall to the ground.",
        "Topple: knock a target prone",
    ),
    "vex": (
        "When you hit and deal damage, your next attack on that target is easier to land.",
        "Vex: advantage on next attack",
    ),
}

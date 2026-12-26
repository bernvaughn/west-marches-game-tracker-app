"""SRD 5.1 data for the Sorcerer, Warlock and Wizard classes and their SRD subclasses.

Source: System Reference Document 5.1 (SRD_CC_v5.1.pdf,
https://media.dndbeyond.com/compendium-images/srd/5.1/SRD_CC_v5.1.pdf), (c) Wizards of the
Coast LLC, licensed under CC-BY-4.0 (https://creativecommons.org/licenses/by/4.0/).
Pages read: Sorcerer and Draconic Bloodline 42-45; Warlock, invocations and The Fiend 46-51;
Wizard and School of Evocation 52-54. Descriptions are short summaries, not the SRD text.
Spell lists and per-rest choices stay as text. Uses, rests and class-table columns fill the
number fields.
"""

from character_options.srd import (
    SrdClass,
    SrdFeature,
    SrdOption,
    SrdSubclass,
    max_hp_per_class_level,
)
from character_options.srd.edition2014_multiclass_traits import _armor, _train

EDITION = "2014"


def _table(columns, *rows):
    return {
        "columns": list(columns),
        "rows": [{"level": r[0], "values": list(r[1:])} for r in rows],
    }


def _proficiencies(die, saves, skills, weapons, armor, effects=()):
    return SrdFeature(
        "Proficiencies",
        1,
        f"Hit Die d{die} per level. Armor: {armor}. Weapons: {weapons}. Tools: none. "
        "Choose 2 skill proficiencies from the list.",
        grants_saves=saves,
        choice_kind="skill",
        choice_count=2,
        choice_from=skills,
        class_role="first",
        effects=effects,
    )


def _asi(level):
    return SrdFeature(
        "Ability Score Improvement" if level == 4 else f"Ability Score Improvement (level {level})",
        level,
        "Raise one ability score by 2 or two scores by 1 (maximum 20), or take a feat "
        "if your table uses feats.",
        choice_kind="feat",
        choice_count=1,
    )


METAMAGIC_OPTIONS = (
    SrdOption(
        "Careful Spell",
        "1 Sorcery Point. Chosen creatures, up to your Charisma modifier, automatically "
        "succeed on their saves against your spell and take no damage on a success.",
    ),
    SrdOption(
        "Distant Spell",
        "1 Sorcery Point. Double the range of a spell with range 5 feet or more, or give a "
        "Touch spell a range of 30 feet.",
    ),
    SrdOption(
        "Empowered Spell",
        "1 Sorcery Point. Reroll up to your Charisma modifier of the damage dice. "
        "You can use it with another Metamagic option.",
    ),
    SrdOption(
        "Extended Spell",
        "1 Sorcery Point. Double the duration of a spell of 1 minute or longer, up to 24 hours.",
    ),
    SrdOption(
        "Heightened Spell",
        "3 Sorcery Points. One target of a spell with a saving throw has Disadvantage "
        "on its first save.",
    ),
    SrdOption(
        "Quickened Spell",
        "2 Sorcery Points. Cast a spell with a casting time of 1 action as a bonus action.",
    ),
    SrdOption(
        "Subtle Spell",
        "1 Sorcery Point. Cast a spell without Somatic or Verbal components.",
    ),
    SrdOption(
        "Twinned Spell",
        "Sorcery Points equal to the spell's level (1 for a cantrip). Target a second "
        "creature with a single-target spell that cannot reach more at a higher level.",
    ),
)


def _metamagic(name, level, count, text):
    return SrdFeature(
        name, level, text, choice_kind="option", choice_count=count, options=METAMAGIC_OPTIONS
    )


def _dragon(color, damage):
    return SrdOption(color, f"{color} dragon ancestor. Your draconic damage type is {damage}.")


DRAGON_ANCESTORS = (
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
)

SORCERER = SrdClass(
    "Sorcerer",
    features=(
        _proficiencies(
            6,
            ("constitution", "charisma"),
            ("arcana", "deception", "insight", "intimidation", "persuasion", "religion"),
            "daggers, darts, slings, quarterstaffs, light crossbows",
            "none",
            effects=_train("dagger", "dart", "sling", "quarterstaff", "light_crossbow"),
        ),
        SrdFeature(
            "Spellcasting",
            1,
            "Cast Sorcerer spells using Charisma, with your own spells known. Cantrips known, "
            "spells known and spell slots grow as the Sorcerer table shows. Your focus can be "
            "an arcane focus.",
            level_table=_table(
                ["Cantrips", "Spells Known"],
                (1, "4", "2"),
                (2, "4", "3"),
                (3, "4", "4"),
                (4, "5", "5"),
                (5, "5", "6"),
                (6, "5", "7"),
                (7, "5", "8"),
                (8, "5", "9"),
                (9, "5", "10"),
                (10, "6", "11"),
                (11, "6", "12"),
                (13, "6", "13"),
                (15, "6", "14"),
                (17, "6", "15"),
            ),
            effects=({"target": "spellcasting", "key": "charisma", "amount": "full_caster"},),
        ),
        SrdFeature(
            "Sorcerous Origin",
            1,
            "Choose the source of your innate magic. It grants features at levels 1, 6, 14 and 18.",
            choice_kind="subclass",
            choice_count=1,
        ),
        SrdFeature(
            "Font of Magic",
            2,
            "You have Sorcery Points that grow with level. Convert spell slots to points, or "
            "spend points to create spell slots of level 5 or lower.",
            uses_kind="table",
            resource="sorcery_points",
            recharge="long",
            level_table=_table(
                ["Sorcery Points"],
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
        _metamagic(
            "Metamagic",
            3,
            2,
            "Gain two Metamagic options. Spend Sorcery Points to alter your spells. "
            "Swap one option when you gain a Sorcerer level.",
        ),
        _asi(4),
        _asi(8),
        _metamagic("Metamagic (level 10)", 10, 1, "Gain one more Metamagic option."),
        _asi(12),
        _asi(16),
        _metamagic("Metamagic (level 17)", 17, 1, "Gain one more Metamagic option."),
        _asi(19),
        SrdFeature(
            "Sorcerous Restoration",
            20,
            "Regain 4 expended Sorcery Points whenever you finish a short rest.",
        ),
    ),
    subclasses=(
        SrdSubclass(
            "Draconic Bloodline",
            "Your innate magic comes from draconic magic in your blood.",
            features=(
                SrdFeature(
                    "Dragon Ancestor",
                    1,
                    "Choose a dragon type. You speak, read and write Draconic, and double your "
                    "proficiency bonus on Charisma checks with dragons. The type sets your "
                    "draconic damage type.",
                    choice_kind="option",
                    choice_count=1,
                    options=DRAGON_ANCESTORS,
                ),
                SrdFeature(
                    "Draconic Resilience",
                    1,
                    "Hit point maximum rises by 1 per Sorcerer level. Without armor, your base "
                    "AC is 13 plus your Dexterity modifier.",
                    effects=(
                        max_hp_per_class_level(1),
                        {
                            "target": "ac_base",
                            "amount": "fixed",
                            "value": 3,
                            "condition": "no_armor",
                        },
                    ),
                ),
                SrdFeature(
                    "Elemental Affinity",
                    6,
                    "When you cast a spell that deals your draconic damage type, add your "
                    "Charisma modifier to one damage roll. Spend 1 Sorcery Point for 1 hour "
                    "of resistance to that type.",
                ),
                SrdFeature(
                    "Dragon Wings",
                    14,
                    "Bonus action: sprout wings for a flying speed equal to your walking "
                    "speed. You cannot do this while wearing armor that blocks them. "
                    "Dismiss them as a bonus action.",
                ),
                SrdFeature(
                    "Draconic Presence",
                    18,
                    "Spend 5 Sorcery Points to project an aura of awe or fear for 1 minute, "
                    "60 feet around you. Concentration. Creatures that fail a Wisdom save "
                    "are charmed or frightened.",
                ),
            ),
        ),
    ),
)

INVOCATION_OPTIONS = (
    SrdOption(
        "Agonizing Blast",
        "Prerequisite: eldritch blast cantrip. Add your Charisma modifier to the damage "
        "of eldritch blast.",
    ),
    SrdOption("Armor of Shadows", "Cast mage armor on yourself at will, without a slot."),
    SrdOption(
        "Ascendant Step",
        "Prerequisite: level 9. Cast levitate on yourself at will, without a slot.",
    ),
    SrdOption("Beast Speech", "Cast speak with animals at will, without a slot."),
    SrdOption("Beguiling Influence", "Gain proficiency in Deception and Persuasion."),
    SrdOption(
        "Bewitching Whispers",
        "Prerequisite: level 7. Cast compulsion once with a Warlock slot. Regain it "
        "after a long rest.",
    ),
    SrdOption(
        "Book of Ancient Secrets",
        "Prerequisite: Pact of the Tome. Inscribe ritual spells in your Book of Shadows "
        "and cast them as rituals.",
    ),
    SrdOption(
        "Chains of Carceri",
        "Prerequisite: level 15, Pact of the Chain. Cast hold monster at will on a "
        "celestial, fiend or elemental, without a slot.",
    ),
    SrdOption(
        "Devil's Sight",
        "See normally in darkness, magical and not, to a distance of 120 feet.",
    ),
    SrdOption(
        "Dreadful Word",
        "Prerequisite: level 7. Cast confusion once with a Warlock slot. Regain it "
        "after a long rest.",
    ),
    SrdOption("Eldritch Sight", "Cast detect magic at will, without a slot."),
    SrdOption(
        "Eldritch Spear",
        "Prerequisite: eldritch blast cantrip. Eldritch blast has a range of 300 feet.",
    ),
    SrdOption("Eyes of the Rune Keeper", "You can read all writing."),
    SrdOption(
        "Fiendish Vigor",
        "Cast false life on yourself at will as a level 1 spell, without a slot.",
    ),
    SrdOption(
        "Gaze of Two Minds",
        "Touch a willing humanoid and perceive through its senses until the end of your "
        "next turn, while within the same plane.",
    ),
    SrdOption(
        "Lifedrinker",
        "Prerequisite: level 12, Pact of the Blade. Your pact weapon deals extra necrotic "
        "damage equal to your Charisma modifier (minimum 1).",
    ),
    SrdOption("Mask of Many Faces", "Cast disguise self at will, without a slot."),
    SrdOption(
        "Master of Myriad Forms",
        "Prerequisite: level 15. Cast alter self at will, without a slot.",
    ),
    SrdOption(
        "Minions of Chaos",
        "Prerequisite: level 9. Cast conjure elemental once with a Warlock slot. Regain "
        "it after a long rest.",
    ),
    SrdOption(
        "Mire the Mind",
        "Prerequisite: level 5. Cast slow once with a Warlock slot. Regain it after a long rest.",
    ),
    SrdOption("Misty Visions", "Cast silent image at will, without a slot."),
    SrdOption(
        "One with Shadows",
        "Prerequisite: level 5. In dim light or darkness, use an action to become invisible "
        "until you move or take an action.",
    ),
    SrdOption(
        "Otherworldly Leap",
        "Prerequisite: level 9. Cast jump on yourself at will, without a slot.",
    ),
    SrdOption(
        "Repelling Blast",
        "Prerequisite: eldritch blast cantrip. A creature hit by eldritch blast is pushed "
        "up to 10 feet away.",
    ),
    SrdOption(
        "Sculptor of Flesh",
        "Prerequisite: level 7. Cast polymorph once with a Warlock slot. Regain it after "
        "a long rest.",
    ),
    SrdOption(
        "Sign of Ill Omen",
        "Prerequisite: level 5. Cast bestow curse once with a Warlock slot. Regain it "
        "after a long rest.",
    ),
    SrdOption(
        "Thief of Five Fates",
        "Cast bane once with a Warlock slot. Regain it after a long rest.",
    ),
    SrdOption(
        "Thirsting Blade",
        "Prerequisite: level 5, Pact of the Blade. Attack twice with your pact weapon "
        "when you take the Attack action.",
    ),
    SrdOption(
        "Visions of Distant Realms",
        "Prerequisite: level 15. Cast arcane eye at will, without a slot.",
    ),
    SrdOption(
        "Voice of the Chain Master",
        "Prerequisite: Pact of the Chain. Speak and sense through your familiar while "
        "within the same plane.",
    ),
    SrdOption(
        "Whispers of the Grave",
        "Prerequisite: level 9. Cast speak with dead at will, without a slot.",
    ),
    SrdOption(
        "Witch Sight",
        "Prerequisite: level 15. See the true form of shapechangers and creatures "
        "disguised by magic within 30 feet.",
    ),
)

PACT_BOONS = (
    SrdOption(
        "Pact of the Chain",
        "Learn find familiar and cast it as a ritual. Your familiar can take special forms "
        "such as imp, quasit, pseudodragon or sprite, and you can give up an attack for it.",
    ),
    SrdOption(
        "Pact of the Blade",
        "Create a pact weapon as an action, or bond with a magic weapon. You are proficient "
        "with it, and it counts as magical.",
    ),
    SrdOption(
        "Pact of the Tome",
        "Gain a Book of Shadows with three cantrips from any class's list. They count as "
        "Warlock cantrips for you.",
    ),
)


def _arcanum(spell_level, level, first=False):
    text = f"Choose a level {spell_level} Warlock spell. Cast it once per long rest, no slot."
    if first:
        text += " You gain more at levels 13, 15 and 17, one of each higher spell level."
    return SrdFeature(
        f"Mystic Arcanum (level {spell_level} spell)",
        level,
        text,
        uses_kind="fixed",
        uses_count=1,
        recharge="long",
    )


WARLOCK = SrdClass(
    "Warlock",
    features=(
        _proficiencies(
            8,
            ("wisdom", "charisma"),
            (
                "arcana",
                "deception",
                "history",
                "intimidation",
                "investigation",
                "nature",
                "religion",
            ),
            "simple weapons",
            "light armor",
            # Not modelled: the Pact of the Blade pact weapon.
            effects=_train("simple") + _armor("light"),
        ),
        SrdFeature(
            "Otherworldly Patron",
            1,
            "Choose the being that grants your power. It grants features at levels 1, 6, 10 "
            "and 14.",
            choice_kind="subclass",
            choice_count=1,
        ),
        SrdFeature(
            "Pact Magic",
            1,
            "Cast Warlock spells using Charisma. Slots are all one level and return after a "
            "short or long rest. Cantrips and spells known grow with level.",
            level_table=_table(
                ["Cantrips", "Spells Known"],
                (1, "2", "2"),
                (2, "2", "3"),
                (3, "2", "4"),
                (4, "3", "5"),
                (5, "3", "6"),
                (6, "3", "7"),
                (7, "3", "8"),
                (8, "3", "9"),
                (9, "3", "10"),
                (10, "4", "10"),
                (11, "4", "11"),
                (13, "4", "12"),
                (15, "4", "13"),
                (17, "4", "14"),
                (19, "4", "15"),
            ),
            effects=({"target": "spellcasting", "key": "charisma", "amount": "pact_magic"},),
        ),
        SrdFeature(
            "Eldritch Invocations",
            2,
            "Gain two invocations. You know more at levels 5, 7, 9, 12, 15 and 18 (3 to 8 "
            "in total), and can swap one when you gain a level.",
            choice_kind="option",
            choice_count=0,
            choice_count_kind="table",
            options=INVOCATION_OPTIONS,
            level_table=_table(
                ["Invocations Known"],
                (2, "2"),
                (5, "3"),
                (7, "4"),
                (9, "5"),
                (12, "6"),
                (15, "7"),
                (18, "8"),
            ),
        ),
        SrdFeature(
            "Pact Boon",
            3,
            "Choose a gift from your patron: a familiar, a pact weapon or a Book of Shadows.",
            choice_kind="option",
            choice_count=1,
            options=PACT_BOONS,
        ),
        _asi(4),
        _asi(8),
        _arcanum(6, 11, first=True),
        _asi(12),
        _arcanum(7, 13),
        _arcanum(8, 15),
        _asi(16),
        _arcanum(9, 17),
        _asi(19),
        SrdFeature(
            "Eldritch Master",
            20,
            "Spend 1 minute to call on your patron and regain all expended Pact Magic slots. "
            "Once per long rest.",
            uses_kind="fixed",
            uses_count=1,
            recharge="long",
        ),
    ),
    subclasses=(
        SrdSubclass(
            "The Fiend",
            "You bargained with a fiend from the lower planes.",
            features=(
                SrdFeature(
                    "Expanded Spell List",
                    1,
                    "Fiend spells join the Warlock list, such as burning hands, command, "
                    "scorching ray, fireball, wall of fire and flame strike.",
                ),
                SrdFeature(
                    "Dark One's Blessing",
                    1,
                    "When you reduce a hostile creature to 0 hit points, gain temporary hit "
                    "points equal to your Charisma modifier plus your Warlock level.",
                ),
                SrdFeature(
                    "Dark One's Own Luck",
                    6,
                    "Add a d10 to an ability check or saving throw after you roll. Once per "
                    "short or long rest.",
                    uses_kind="fixed",
                    uses_count=1,
                    recharge="short_or_long",
                ),
                SrdFeature(
                    "Fiendish Resilience",
                    10,
                    "After a short or long rest, choose one damage type. You resist it until "
                    "you choose another. Magical and silvered weapons bypass it.",
                ),
                SrdFeature(
                    "Hurl Through Hell",
                    14,
                    "When you hit with an attack, banish the target through the lower planes. "
                    "It returns at the end of your next turn and takes psychic damage if it "
                    "is not a fiend. Once per long rest.",
                    uses_kind="fixed",
                    uses_count=1,
                    recharge="long",
                ),
            ),
        ),
    ),
)

WIZARD = SrdClass(
    "Wizard",
    features=(
        _proficiencies(
            6,
            ("intelligence", "wisdom"),
            ("arcana", "history", "insight", "investigation", "medicine", "religion"),
            "daggers, darts, slings, quarterstaffs, light crossbows",
            "none",
            effects=_train("dagger", "dart", "sling", "quarterstaff", "light_crossbow"),
        ),
        SrdFeature(
            "Spellcasting",
            1,
            "Cast Wizard spells using Intelligence from a spellbook. Prepare spells equal to "
            "your Intelligence modifier plus Wizard level. You can cast spells with the "
            "ritual tag as rituals, and copy new spells into your book.",
            level_table=_table(
                ["Cantrips"],
                (1, "3"),
                (4, "4"),
                (10, "5"),
            ),
            effects=({"target": "spellcasting", "key": "intelligence", "amount": "full_caster"},),
        ),
        SrdFeature(
            "Arcane Recovery",
            1,
            "Once per day after a short rest, regain spell slots with a combined level up "
            "to half your Wizard level (rounded up). None can be level 6 or higher.",
        ),
        SrdFeature(
            "Arcane Tradition",
            2,
            "Choose a school of magic to study. It grants features at levels 2, 6, 10 and 14.",
            choice_kind="subclass",
            choice_count=1,
        ),
        _asi(4),
        _asi(8),
        _asi(12),
        _asi(16),
        SrdFeature(
            "Spell Mastery",
            18,
            "Choose a level 1 and a level 2 Wizard spell in your book. Cast them at their "
            "lowest level without a slot. Swap one after a long rest.",
        ),
        _asi(19),
        SrdFeature(
            "Signature Spells",
            20,
            "Choose two level 3 Wizard spells in your book. Cast each once at level 3 "
            "without a slot per short or long rest.",
            recharge="short_or_long",
        ),
    ),
    subclasses=(
        SrdSubclass(
            "School of Evocation",
            "You study spells that shape elemental energy.",
            features=(
                SrdFeature(
                    "Evocation Savant",
                    2,
                    "Copying an evocation spell into your book costs half the usual gold and time.",
                ),
                SrdFeature(
                    "Sculpt Spells",
                    2,
                    "When you cast an evocation spell, choose 1 + the spell's level creatures. "
                    "They auto-succeed on the save and take no damage on a success.",
                ),
                SrdFeature(
                    "Potent Cantrip",
                    6,
                    "A target that saves against your damaging cantrip still takes half "
                    "damage on a success.",
                ),
                SrdFeature(
                    "Empowered Evocation",
                    10,
                    "Add your Intelligence modifier to one damage roll of a Wizard evocation "
                    "spell you cast.",
                ),
                SrdFeature(
                    "Overchannel",
                    14,
                    "Deal maximum damage with a Wizard spell of level 1 to 5. The first use "
                    "is free. Each later use before a long rest hurts you, more each time.",
                    recharge="long",
                ),
            ),
        ),
    ),
)

CLASSES = (SORCERER, WARLOCK, WIZARD)

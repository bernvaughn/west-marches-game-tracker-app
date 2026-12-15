"""Spell scroll data from the SRD 5.2.1 (CC-BY-4.0).

Spell names, levels and schools are parsed from the SRD 5.2.1 PDF
(Spell Descriptions chapter), not written from memory. No full
spell text is stored.
"""

from django.db import models

from accounts.plan_limits import require_room

from .magic_types import MagicType
from .models import Item, ItemTag

# Default price per spell level in gold pieces, from the SRD "Spell Scroll
# Costs" table (Equipment chapter). The SRD values a spell scroll at double
# what it costs to scribe (the "Magic Item Rarities and Values" note).
# Cantrip 30 gp and level 1 50 gp are confirmed by the Equipment list.
DEFAULT_PRICES_GP: dict[int, int] = {
    0: 30,
    1: 50,
    2: 200,
    3: 300,
    4: 2000,
    5: 3000,
    6: 20000,
    7: 25000,
    8: 30000,
    9: 100000,
}

LEVELS: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9)


# Rarity per spell level, from the SRD rarity bands for spell scrolls.
def rarity_by_level(level: int) -> str:
    """Rarity key for a spell scroll of the given level."""
    if level <= 1:
        return "common"
    if level <= 3:
        return "uncommon"
    if level <= 5:
        return "rare"
    if level <= 8:
        return "very_rare"
    return "legendary"


def level_label(level: int) -> str:
    """Display label for a spell level tag ("cantrip" for level 0, "level N" for others)."""
    if level == 0:
        return "cantrip"
    return f"level {level}"


def import_spell_scrolls(
    club: models.Model, levels: list[int], prices_cp: dict[int, int]
) -> tuple[int, int, list[str]]:
    """Import one scroll item per SRD spell for ``levels`` in ``club``.

    Returns ``(added, skipped, skipped_names)``. A spell is skipped when an
    item named "Spell Scroll: <name>" already exists in the club (any case,
    including retired). Existing items are never overwritten. Scrolls are
    bulk-created and tagged with "spell scroll", their spell level and their
    school.
    """
    levels_set = set(levels)
    existing = {
        name.lower() for name in Item.objects.filter(club=club).values_list("name", flat=True)
    }
    to_create: list[Item] = []
    skipped_names: list[str] = []
    spell_by_name: dict[str, tuple[int, str]] = {}
    for name, level, school in SPELLS:
        if level not in levels_set:
            continue
        item_name = f"Spell Scroll: {name}"
        if item_name.lower() in existing:
            skipped_names.append(item_name)
            continue
        existing.add(item_name.lower())
        spell_by_name[item_name] = (level, school)
        to_create.append(
            Item(
                club=club,
                name=item_name,
                description=f"Level {level} {school}.",
                rarity=rarity_by_level(level),
                magic_type=MagicType.SCROLL,
                value_cp=prices_cp.get(level, DEFAULT_PRICES_GP[level] * 100),
                no_starting_equipment=True,
            )
        )
    if to_create:
        require_room(club, "items", n=len(to_create))
    Item.objects.bulk_create(to_create)
    # Build tag objects for all needed tags, reusing by lower-case name
    tag_names_needed = {"spell scroll"}
    for item in to_create:
        level, school = spell_by_name[item.name]
        tag_names_needed.add(level_label(level))
        tag_names_needed.add(school)
    existing_tags = {
        tag.name.lower(): tag
        for tag in ItemTag.objects.filter(club=club, name__in=tag_names_needed)
    }
    tag_objects = {}
    for tn in tag_names_needed:
        if tn in existing_tags:
            tag_objects[tn] = existing_tags[tn]
        else:
            tag_objects[tn] = ItemTag.objects.create(club=club, name=tn)
    # Bulk-create M2M relations
    through_model = Item.tags.through
    m2m_relations = []
    for item in to_create:
        level, school = spell_by_name[item.name]
        for tag_name in ("spell scroll", level_label(level), school):
            m2m_relations.append(
                through_model(item_id=item.id, itemtag_id=tag_objects[tag_name].id)
            )
    through_model.objects.bulk_create(m2m_relations, ignore_conflicts=True)
    added = len(to_create)
    return added, len(skipped_names), skipped_names


SRD_ATTRIBUTION = (
    "This work includes material from the System Reference Document 5.2.1 "
    '("SRD 5.2.1") by Wizards of the Coast LLC, available at '
    "https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the "
    "Creative Commons Attribution 4.0 International License, available at "
    "https://creativecommons.org/licenses/by/4.0/legalcode."
)
SRD_SOURCE_URL = "https://www.dndbeyond.com/srd"
SRD_LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/legalcode"

SCHOOLS: tuple[str, ...] = (
    "abjuration",
    "conjuration",
    "divination",
    "enchantment",
    "evocation",
    "illusion",
    "necromancy",
    "transmutation",
)

SPELLS: tuple[tuple[str, int, str], ...] = (
    ("Acid Splash", 0, "evocation"),
    ("Chill Touch", 0, "necromancy"),
    ("Dancing Lights", 0, "illusion"),
    ("Druidcraft", 0, "transmutation"),
    ("Eldritch Blast", 0, "evocation"),
    ("Elementalism", 0, "transmutation"),
    ("Fire Bolt", 0, "evocation"),
    ("Guidance", 0, "divination"),
    ("Light", 0, "evocation"),
    ("Mage Hand", 0, "conjuration"),
    ("Mending", 0, "transmutation"),
    ("Message", 0, "transmutation"),
    ("Minor Illusion", 0, "illusion"),
    ("Poison Spray", 0, "necromancy"),
    ("Prestidigitation", 0, "transmutation"),
    ("Produce Flame", 0, "conjuration"),
    ("Ray of Frost", 0, "evocation"),
    ("Resistance", 0, "abjuration"),
    ("Sacred Flame", 0, "evocation"),
    ("Shillelagh", 0, "transmutation"),
    ("Shocking Grasp", 0, "evocation"),
    ("Sorcerous Burst", 0, "evocation"),
    ("Spare the Dying", 0, "necromancy"),
    ("Starry Wisp", 0, "evocation"),
    ("Thaumaturgy", 0, "transmutation"),
    ("True Strike", 0, "divination"),
    ("Vicious Mockery", 0, "enchantment"),
    ("Alarm", 1, "abjuration"),
    ("Animal Friendship", 1, "enchantment"),
    ("Bane", 1, "enchantment"),
    ("Bless", 1, "enchantment"),
    ("Burning Hands", 1, "evocation"),
    ("Charm Person", 1, "enchantment"),
    ("Chromatic Orb", 1, "evocation"),
    ("Color Spray", 1, "illusion"),
    ("Command", 1, "enchantment"),
    ("Comprehend Languages", 1, "divination"),
    ("Create or Destroy Water", 1, "transmutation"),
    ("Cure Wounds", 1, "abjuration"),
    ("Detect Evil and Good", 1, "divination"),
    ("Detect Magic", 1, "divination"),
    ("Detect Poison and Disease", 1, "divination"),
    ("Disguise Self", 1, "illusion"),
    ("Dissonant Whispers", 1, "enchantment"),
    ("Divine Favor", 1, "transmutation"),
    ("Divine Smite", 1, "evocation"),
    ("Ensnaring Strike", 1, "conjuration"),
    ("Entangle", 1, "conjuration"),
    ("Expeditious Retreat", 1, "transmutation"),
    ("Faerie Fire", 1, "evocation"),
    ("False Life", 1, "necromancy"),
    ("Feather Fall", 1, "transmutation"),
    ("Find Familiar", 1, "conjuration"),
    ("Floating Disk", 1, "conjuration"),
    ("Fog Cloud", 1, "conjuration"),
    ("Goodberry", 1, "conjuration"),
    ("Grease", 1, "conjuration"),
    ("Guiding Bolt", 1, "evocation"),
    ("Healing Word", 1, "abjuration"),
    ("Hellish Rebuke", 1, "evocation"),
    ("Heroism", 1, "enchantment"),
    ("Hex", 1, "enchantment"),
    ("Hideous Laughter", 1, "enchantment"),
    ("Hunter's Mark", 1, "divination"),
    ("Ice Knife", 1, "conjuration"),
    ("Identify", 1, "divination"),
    ("Illusory Script", 1, "illusion"),
    ("Inflict Wounds", 1, "necromancy"),
    ("Jump", 1, "transmutation"),
    ("Longstrider", 1, "transmutation"),
    ("Mage Armor", 1, "abjuration"),
    ("Magic Missile", 1, "evocation"),
    ("Protection from Evil and Good", 1, "abjuration"),
    ("Purify Food and Drink", 1, "transmutation"),
    ("Ray of Sickness", 1, "necromancy"),
    ("Sanctuary", 1, "abjuration"),
    ("Searing Smite", 1, "evocation"),
    ("Shield", 1, "abjuration"),
    ("Shield of Faith", 1, "abjuration"),
    ("Silent Image", 1, "illusion"),
    ("Sleep", 1, "enchantment"),
    ("Speak with Animals", 1, "divination"),
    ("Thunderwave", 1, "evocation"),
    ("Unseen Servant", 1, "conjuration"),
    ("Acid Arrow", 2, "evocation"),
    ("Aid", 2, "abjuration"),
    ("Alter Self", 2, "transmutation"),
    ("Animal Messenger", 2, "enchantment"),
    ("Arcane Lock", 2, "abjuration"),
    ("Arcanist's Magic Aura", 2, "illusion"),
    ("Augury", 2, "divination"),
    ("Barkskin", 2, "transmutation"),
    ("Blindness/Deafness", 2, "transmutation"),
    ("Blur", 2, "illusion"),
    ("Calm Emotions", 2, "enchantment"),
    ("Continual Flame", 2, "evocation"),
    ("Darkness", 2, "evocation"),
    ("Darkvision", 2, "transmutation"),
    ("Detect Thoughts", 2, "divination"),
    ("Dragon's Breath", 2, "transmutation"),
    ("Enhance Ability", 2, "transmutation"),
    ("Enlarge/Reduce", 2, "transmutation"),
    ("Enthrall", 2, "enchantment"),
    ("Find Steed", 2, "conjuration"),
    ("Find Traps", 2, "divination"),
    ("Flame Blade", 2, "evocation"),
    ("Flaming Sphere", 2, "conjuration"),
    ("Gentle Repose", 2, "necromancy"),
    ("Gust of Wind", 2, "evocation"),
    ("Heat Metal", 2, "transmutation"),
    ("Hold Person", 2, "enchantment"),
    ("Invisibility", 2, "illusion"),
    ("Knock", 2, "transmutation"),
    ("Lesser Restoration", 2, "abjuration"),
    ("Levitate", 2, "transmutation"),
    ("Locate Animals or Plants", 2, "divination"),
    ("Locate Object", 2, "divination"),
    ("Magic Mouth", 2, "illusion"),
    ("Magic Weapon", 2, "transmutation"),
    ("Mind Spike", 2, "divination"),
    ("Mirror Image", 2, "illusion"),
    ("Misty Step", 2, "conjuration"),
    ("Moonbeam", 2, "evocation"),
    ("Pass without Trace", 2, "abjuration"),
    ("Phantasmal Force", 2, "illusion"),
    ("Prayer of Healing", 2, "abjuration"),
    ("Protection from Poison", 2, "abjuration"),
    ("Ray of Enfeeblement", 2, "necromancy"),
    ("Rope Trick", 2, "transmutation"),
    ("Scorching Ray", 2, "evocation"),
    ("See Invisibility", 2, "divination"),
    ("Shatter", 2, "evocation"),
    ("Shining Smite", 2, "transmutation"),
    ("Silence", 2, "illusion"),
    ("Spider Climb", 2, "transmutation"),
    ("Spike Growth", 2, "transmutation"),
    ("Spiritual Weapon", 2, "evocation"),
    ("Suggestion", 2, "enchantment"),
    ("Warding Bond", 2, "abjuration"),
    ("Web", 2, "conjuration"),
    ("Zone of Truth", 2, "enchantment"),
    ("Animate Dead", 3, "necromancy"),
    ("Beacon of Hope", 3, "abjuration"),
    ("Bestow Curse", 3, "necromancy"),
    ("Blink", 3, "transmutation"),
    ("Call Lightning", 3, "conjuration"),
    ("Clairvoyance", 3, "divination"),
    ("Conjure Animals", 3, "conjuration"),
    ("Counterspell", 3, "abjuration"),
    ("Create Food and Water", 3, "conjuration"),
    ("Daylight", 3, "evocation"),
    ("Dispel Magic", 3, "abjuration"),
    ("Fear", 3, "illusion"),
    ("Fireball", 3, "evocation"),
    ("Fly", 3, "transmutation"),
    ("Gaseous Form", 3, "transmutation"),
    ("Glyph of Warding", 3, "abjuration"),
    ("Haste", 3, "transmutation"),
    ("Hypnotic Pattern", 3, "illusion"),
    ("Lightning Bolt", 3, "evocation"),
    ("Magic Circle", 3, "abjuration"),
    ("Major Image", 3, "illusion"),
    ("Mass Healing Word", 3, "abjuration"),
    ("Meld into Stone", 3, "transmutation"),
    ("Nondetection", 3, "abjuration"),
    ("Phantom Steed", 3, "illusion"),
    ("Plant Growth", 3, "transmutation"),
    ("Protection from Energy", 3, "abjuration"),
    ("Remove Curse", 3, "abjuration"),
    ("Revivify", 3, "necromancy"),
    ("Sending", 3, "divination"),
    ("Sleet Storm", 3, "conjuration"),
    ("Slow", 3, "transmutation"),
    ("Speak with Dead", 3, "necromancy"),
    ("Speak with Plants", 3, "transmutation"),
    ("Spirit Guardians", 3, "conjuration"),
    ("Stinking Cloud", 3, "conjuration"),
    ("Tiny Hut", 3, "evocation"),
    ("Tongues", 3, "divination"),
    ("Vampiric Touch", 3, "necromancy"),
    ("Water Breathing", 3, "transmutation"),
    ("Water Walk", 3, "transmutation"),
    ("Wind Wall", 3, "evocation"),
    ("Arcane Eye", 4, "divination"),
    ("Aura of Life", 4, "abjuration"),
    ("Banishment", 4, "abjuration"),
    ("Black Tentacles", 4, "conjuration"),
    ("Blight", 4, "necromancy"),
    ("Charm Monster", 4, "enchantment"),
    ("Compulsion", 4, "enchantment"),
    ("Confusion", 4, "enchantment"),
    ("Conjure Minor Elementals", 4, "conjuration"),
    ("Conjure Woodland Beings", 4, "conjuration"),
    ("Control Water", 4, "transmutation"),
    ("Death Ward", 4, "abjuration"),
    ("Dimension Door", 4, "conjuration"),
    ("Divination", 4, "divination"),
    ("Dominate Beast", 4, "enchantment"),
    ("Fabricate", 4, "transmutation"),
    ("Faithful Hound", 4, "conjuration"),
    ("Fire Shield", 4, "evocation"),
    ("Freedom of Movement", 4, "abjuration"),
    ("Giant Insect", 4, "conjuration"),
    ("Greater Invisibility", 4, "illusion"),
    ("Guardian of Faith", 4, "conjuration"),
    ("Hallucinatory Terrain", 4, "illusion"),
    ("Ice Storm", 4, "evocation"),
    ("Locate Creature", 4, "divination"),
    ("Phantasmal Killer", 4, "illusion"),
    ("Polymorph", 4, "transmutation"),
    ("Private Sanctum", 4, "abjuration"),
    ("Resilient Sphere", 4, "abjuration"),
    ("Secret Chest", 4, "conjuration"),
    ("Stone Shape", 4, "transmutation"),
    ("Stoneskin", 4, "transmutation"),
    ("Vitriolic Sphere", 4, "evocation"),
    ("Wall of Fire", 4, "evocation"),
    ("Animate Objects", 5, "transmutation"),
    ("Antilife Shell", 5, "abjuration"),
    ("Arcane Hand", 5, "evocation"),
    ("Awaken", 5, "transmutation"),
    ("Cloudkill", 5, "conjuration"),
    ("Commune", 5, "divination"),
    ("Commune with Nature", 5, "divination"),
    ("Cone of Cold", 5, "evocation"),
    ("Conjure Elemental", 5, "conjuration"),
    ("Contact Other Plane", 5, "divination"),
    ("Contagion", 5, "necromancy"),
    ("Creation", 5, "illusion"),
    ("Dispel Evil and Good", 5, "abjuration"),
    ("Dominate Person", 5, "enchantment"),
    ("Dream", 5, "illusion"),
    ("Flame Strike", 5, "evocation"),
    ("Geas", 5, "enchantment"),
    ("Greater Restoration", 5, "abjuration"),
    ("Hallow", 5, "abjuration"),
    ("Hold Monster", 5, "enchantment"),
    ("Insect Plague", 5, "conjuration"),
    ("Legend Lore", 5, "divination"),
    ("Mass Cure Wounds", 5, "abjuration"),
    ("Mislead", 5, "illusion"),
    ("Modify Memory", 5, "enchantment"),
    ("Passwall", 5, "transmutation"),
    ("Planar Binding", 5, "abjuration"),
    ("Raise Dead", 5, "necromancy"),
    ("Reincarnate", 5, "necromancy"),
    ("Scrying", 5, "divination"),
    ("Seeming", 5, "illusion"),
    ("Summon Dragon", 5, "conjuration"),
    ("Telekinesis", 5, "transmutation"),
    ("Telepathic Bond", 5, "divination"),
    ("Teleportation Circle", 5, "conjuration"),
    ("Tree Stride", 5, "conjuration"),
    ("Wall of Force", 5, "evocation"),
    ("Wall of Stone", 5, "evocation"),
    ("Blade Barrier", 6, "evocation"),
    ("Chain Lightning", 6, "evocation"),
    ("Circle of Death", 6, "necromancy"),
    ("Conjure Fey", 6, "conjuration"),
    ("Contingency", 6, "abjuration"),
    ("Create Undead", 6, "necromancy"),
    ("Disintegrate", 6, "transmutation"),
    ("Eyebite", 6, "necromancy"),
    ("Find the Path", 6, "divination"),
    ("Flesh to Stone", 6, "transmutation"),
    ("Forbiddance", 6, "abjuration"),
    ("Freezing Sphere", 6, "evocation"),
    ("Globe of Invulnerability", 6, "abjuration"),
    ("Guards and Wards", 6, "abjuration"),
    ("Harm", 6, "necromancy"),
    ("Heal", 6, "abjuration"),
    ("Heroes' Feast", 6, "conjuration"),
    ("Instant Summons", 6, "conjuration"),
    ("Irresistible Dance", 6, "enchantment"),
    ("Magic Jar", 6, "necromancy"),
    ("Mass Suggestion", 6, "enchantment"),
    ("Move Earth", 6, "transmutation"),
    ("Planar Ally", 6, "conjuration"),
    ("Programmed Illusion", 6, "illusion"),
    ("Sunbeam", 6, "evocation"),
    ("Transport via Plants", 6, "conjuration"),
    ("True Seeing", 6, "divination"),
    ("Wall of Ice", 6, "evocation"),
    ("Wall of Thorns", 6, "conjuration"),
    ("Wind Walk", 6, "transmutation"),
    ("Word of Recall", 6, "conjuration"),
    ("Arcane Sword", 7, "evocation"),
    ("Conjure Celestial", 7, "conjuration"),
    ("Delayed Blast Fireball", 7, "evocation"),
    ("Divine Word", 7, "evocation"),
    ("Etherealness", 7, "conjuration"),
    ("Finger of Death", 7, "necromancy"),
    ("Fire Storm", 7, "evocation"),
    ("Forcecage", 7, "evocation"),
    ("Magnificent Mansion", 7, "conjuration"),
    ("Mirage Arcane", 7, "illusion"),
    ("Plane Shift", 7, "conjuration"),
    ("Prismatic Spray", 7, "evocation"),
    ("Project Image", 7, "illusion"),
    ("Regenerate", 7, "transmutation"),
    ("Resurrection", 7, "necromancy"),
    ("Reverse Gravity", 7, "transmutation"),
    ("Sequester", 7, "transmutation"),
    ("Simulacrum", 7, "illusion"),
    ("Symbol", 7, "abjuration"),
    ("Teleport", 7, "conjuration"),
    ("Animal Shapes", 8, "transmutation"),
    ("Antimagic Field", 8, "abjuration"),
    ("Antipathy/Sympathy", 8, "enchantment"),
    ("Befuddlement", 8, "enchantment"),
    ("Clone", 8, "necromancy"),
    ("Control Weather", 8, "transmutation"),
    ("Demiplane", 8, "conjuration"),
    ("Dominate Monster", 8, "enchantment"),
    ("Earthquake", 8, "transmutation"),
    ("Glibness", 8, "enchantment"),
    ("Holy Aura", 8, "abjuration"),
    ("Incendiary Cloud", 8, "conjuration"),
    ("Maze", 8, "conjuration"),
    ("Mind Blank", 8, "abjuration"),
    ("Power Word Stun", 8, "enchantment"),
    ("Sunburst", 8, "evocation"),
    ("Tsunami", 8, "conjuration"),
    ("Astral Projection", 9, "necromancy"),
    ("Foresight", 9, "divination"),
    ("Gate", 9, "conjuration"),
    ("Imprisonment", 9, "abjuration"),
    ("Mass Heal", 9, "abjuration"),
    ("Meteor Swarm", 9, "evocation"),
    ("Power Word Heal", 9, "enchantment"),
    ("Power Word Kill", 9, "enchantment"),
    ("Prismatic Wall", 9, "abjuration"),
    ("Shapechange", 9, "transmutation"),
    ("Storm of Vengeance", 9, "conjuration"),
    ("Time Stop", 9, "transmutation"),
    ("True Polymorph", 9, "transmutation"),
    ("True Resurrection", 9, "necromancy"),
    ("Weird", 9, "illusion"),
    ("Wish", 9, "conjuration"),
)

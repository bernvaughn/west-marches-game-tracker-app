"""Mark seeded SRD items and spell scrolls in existing clubs.

Names are literals, so the migration does not depend on app code. Enchanted items
are never marked. Retired rows are marked too.
"""

from django.db import migrations

SRD_ITEM_NAMES = [
    'Acid', "Alchemist's Fire", 'Amulet (Holy Symbol)', 'Antitoxin', 'Arrows', 'Backpack',
    'Ball Bearings', 'Barrel', 'Basket', 'Battleaxe', 'Bedroll', 'Bell', 'Blanket',
    'Block and Tackle', 'Book', 'Bottle, Glass', "Brewer's Supplies (Artisan's Tools)",
    'Bucket', "Burglar's Pack", "Calligrapher's Supplies (Artisan's Tools)", 'Caltrops',
    'Candle', "Carpenter's Tools (Artisan's Tools)", 'Case, Crossbow Bolt', 'Chain',
    'Chain Mail', 'Chain Shirt', 'Chest', "Climber's Kit", 'Club', 'Common Clothes',
    'Component Pouch', 'Costume', 'Crossbow Bolts', 'Crowbar', 'Crystal (Arcane Focus)',
    'Dagger', 'Dart', 'Dice (Gaming Set)', "Diplomat's Pack", 'Disguise Kit',
    'Dragonchess (Gaming Set)', 'Drum (Musical Instrument)', "Dungeoneer's Pack",
    'Emblem (Holy Symbol)', "Entertainer's Pack", "Explorer's Pack", 'Fine Clothes',
    'Firearm Bullets', 'Flail', 'Flask', 'Flute (Musical Instrument)', 'Forgery Kit',
    'Grappling Hook', 'Greataxe', 'Greatsword', 'Handaxe', "Healer's Kit", 'Herbalism Kit',
    'History (Book)', 'Holy Water', 'Horn (Musical Instrument)', 'Hunting Trap', 'Ink (1 oz)',
    'Ink Pen', 'Javelin', 'Jug', 'Ladder', 'Lamp', 'Lantern, Bullseye', 'Lantern, Hooded',
    'Leather Armor', "Leatherworker's Tools (Artisan's Tools)", 'Light Crossbow', 'Lock',
    'Longbow', 'Longsword', 'Lute (Musical Instrument)', 'Lyre (Musical Instrument)', 'Mace',
    'Magnifying Glass', 'Manacles', 'Map', 'Map Case', "Mason's Tools (Artisan's Tools)",
    "Merchant's Scale", 'Mirror', "Navigator's Tools", 'Needles', 'Net', 'Oil (flask)',
    'Orb (Arcane Focus)', 'Paper (one sheet)', 'Parchment (one sheet)', 'Perfume (vial)',
    'Playing Cards (Gaming Set)', 'Poison, Basic', 'Pole', 'Pot, Iron',
    "Potter's Tools (Artisan's Tools)", 'Pouch', 'Prayers (Book)', "Priest's Pack",
    'Quarterstaff', 'Quiver', 'Ram, Portable', 'Rapier', 'Ration', 'Reliquary (Holy Symbol)',
    'Robe', 'Rod (Arcane Focus)', 'Rope', 'Sack', 'Scale Mail', "Scholar's Pack", 'Scimitar',
    'Scroll Case', 'Shield', 'Shortbow', 'Shortsword', 'Shovel', 'Sickle', 'Signal Whistle',
    'Signet Ring', 'Sling Bullets', "Smith's Tools (Artisan's Tools)", 'Spear', 'Spellbook',
    'Spikes, Iron', 'Sprig of Mistletoe (Druidic Focus)', 'Spyglass', 'Staff (Arcane Focus)',
    'Staff (Druidic Focus)', 'String', 'Studded Leather Armor', 'Tent', "Thieves' Tools",
    'Three-Dragon Ante (Gaming Set)', 'Tinderbox', "Tinker's Tools (Artisan's Tools)", 'Torch',
    "Traveler's Clothes", 'Vial', 'Wand (Arcane Focus)', 'Warhammer', 'Waterskin',
    "Weaver's Tools (Artisan's Tools)", "Woodcarver's Tools (Artisan's Tools)",
    'Yew Wand (Druidic Focus)',
]

SRD_SPELL_NAMES = [
    'Acid Splash', 'Chill Touch', 'Dancing Lights', 'Druidcraft', 'Eldritch Blast',
    'Elementalism', 'Fire Bolt', 'Guidance', 'Light', 'Mage Hand', 'Mending', 'Message',
    'Minor Illusion', 'Poison Spray', 'Prestidigitation', 'Produce Flame', 'Ray of Frost',
    'Resistance', 'Sacred Flame', 'Shillelagh', 'Shocking Grasp', 'Sorcerous Burst',
    'Spare the Dying', 'Starry Wisp', 'Thaumaturgy', 'True Strike', 'Vicious Mockery', 'Alarm',
    'Animal Friendship', 'Bane', 'Bless', 'Burning Hands', 'Charm Person', 'Chromatic Orb',
    'Color Spray', 'Command', 'Comprehend Languages', 'Create or Destroy Water', 'Cure Wounds',
    'Detect Evil and Good', 'Detect Magic', 'Detect Poison and Disease', 'Disguise Self',
    'Dissonant Whispers', 'Divine Favor', 'Divine Smite', 'Ensnaring Strike', 'Entangle',
    'Expeditious Retreat', 'Faerie Fire', 'False Life', 'Feather Fall', 'Find Familiar',
    'Floating Disk', 'Fog Cloud', 'Goodberry', 'Grease', 'Guiding Bolt', 'Healing Word',
    'Hellish Rebuke', 'Heroism', 'Hex', 'Hideous Laughter', "Hunter's Mark", 'Ice Knife',
    'Identify', 'Illusory Script', 'Inflict Wounds', 'Jump', 'Longstrider', 'Mage Armor',
    'Magic Missile', 'Protection from Evil and Good', 'Purify Food and Drink',
    'Ray of Sickness', 'Sanctuary', 'Searing Smite', 'Shield', 'Shield of Faith',
    'Silent Image', 'Sleep', 'Speak with Animals', 'Thunderwave', 'Unseen Servant',
    'Acid Arrow', 'Aid', 'Alter Self', 'Animal Messenger', 'Arcane Lock',
    "Arcanist's Magic Aura", 'Augury', 'Barkskin', 'Blindness/Deafness', 'Blur',
    'Calm Emotions', 'Continual Flame', 'Darkness', 'Darkvision', 'Detect Thoughts',
    "Dragon's Breath", 'Enhance Ability', 'Enlarge/Reduce', 'Enthrall', 'Find Steed',
    'Find Traps', 'Flame Blade', 'Flaming Sphere', 'Gentle Repose', 'Gust of Wind',
    'Heat Metal', 'Hold Person', 'Invisibility', 'Knock', 'Lesser Restoration', 'Levitate',
    'Locate Animals or Plants', 'Locate Object', 'Magic Mouth', 'Magic Weapon', 'Mind Spike',
    'Mirror Image', 'Misty Step', 'Moonbeam', 'Pass without Trace', 'Phantasmal Force',
    'Prayer of Healing', 'Protection from Poison', 'Ray of Enfeeblement', 'Rope Trick',
    'Scorching Ray', 'See Invisibility', 'Shatter', 'Shining Smite', 'Silence', 'Spider Climb',
    'Spike Growth', 'Spiritual Weapon', 'Suggestion', 'Warding Bond', 'Web', 'Zone of Truth',
    'Animate Dead', 'Beacon of Hope', 'Bestow Curse', 'Blink', 'Call Lightning',
    'Clairvoyance', 'Conjure Animals', 'Counterspell', 'Create Food and Water', 'Daylight',
    'Dispel Magic', 'Fear', 'Fireball', 'Fly', 'Gaseous Form', 'Glyph of Warding', 'Haste',
    'Hypnotic Pattern', 'Lightning Bolt', 'Magic Circle', 'Major Image', 'Mass Healing Word',
    'Meld into Stone', 'Nondetection', 'Phantom Steed', 'Plant Growth',
    'Protection from Energy', 'Remove Curse', 'Revivify', 'Sending', 'Sleet Storm', 'Slow',
    'Speak with Dead', 'Speak with Plants', 'Spirit Guardians', 'Stinking Cloud', 'Tiny Hut',
    'Tongues', 'Vampiric Touch', 'Water Breathing', 'Water Walk', 'Wind Wall', 'Arcane Eye',
    'Aura of Life', 'Banishment', 'Black Tentacles', 'Blight', 'Charm Monster', 'Compulsion',
    'Confusion', 'Conjure Minor Elementals', 'Conjure Woodland Beings', 'Control Water',
    'Death Ward', 'Dimension Door', 'Divination', 'Dominate Beast', 'Fabricate',
    'Faithful Hound', 'Fire Shield', 'Freedom of Movement', 'Giant Insect',
    'Greater Invisibility', 'Guardian of Faith', 'Hallucinatory Terrain', 'Ice Storm',
    'Locate Creature', 'Phantasmal Killer', 'Polymorph', 'Private Sanctum', 'Resilient Sphere',
    'Secret Chest', 'Stone Shape', 'Stoneskin', 'Vitriolic Sphere', 'Wall of Fire',
    'Animate Objects', 'Antilife Shell', 'Arcane Hand', 'Awaken', 'Cloudkill', 'Commune',
    'Commune with Nature', 'Cone of Cold', 'Conjure Elemental', 'Contact Other Plane',
    'Contagion', 'Creation', 'Dispel Evil and Good', 'Dominate Person', 'Dream',
    'Flame Strike', 'Geas', 'Greater Restoration', 'Hallow', 'Hold Monster', 'Insect Plague',
    'Legend Lore', 'Mass Cure Wounds', 'Mislead', 'Modify Memory', 'Passwall',
    'Planar Binding', 'Raise Dead', 'Reincarnate', 'Scrying', 'Seeming', 'Summon Dragon',
    'Telekinesis', 'Telepathic Bond', 'Teleportation Circle', 'Tree Stride', 'Wall of Force',
    'Wall of Stone', 'Blade Barrier', 'Chain Lightning', 'Circle of Death', 'Conjure Fey',
    'Contingency', 'Create Undead', 'Disintegrate', 'Eyebite', 'Find the Path',
    'Flesh to Stone', 'Forbiddance', 'Freezing Sphere', 'Globe of Invulnerability',
    'Guards and Wards', 'Harm', 'Heal', "Heroes' Feast", 'Instant Summons',
    'Irresistible Dance', 'Magic Jar', 'Mass Suggestion', 'Move Earth', 'Planar Ally',
    'Programmed Illusion', 'Sunbeam', 'Transport via Plants', 'True Seeing', 'Wall of Ice',
    'Wall of Thorns', 'Wind Walk', 'Word of Recall', 'Arcane Sword', 'Conjure Celestial',
    'Delayed Blast Fireball', 'Divine Word', 'Etherealness', 'Finger of Death', 'Fire Storm',
    'Forcecage', 'Magnificent Mansion', 'Mirage Arcane', 'Plane Shift', 'Prismatic Spray',
    'Project Image', 'Regenerate', 'Resurrection', 'Reverse Gravity', 'Sequester',
    'Simulacrum', 'Symbol', 'Teleport', 'Animal Shapes', 'Antimagic Field',
    'Antipathy/Sympathy', 'Befuddlement', 'Clone', 'Control Weather', 'Demiplane',
    'Dominate Monster', 'Earthquake', 'Glibness', 'Holy Aura', 'Incendiary Cloud', 'Maze',
    'Mind Blank', 'Power Word Stun', 'Sunburst', 'Tsunami', 'Astral Projection', 'Foresight',
    'Gate', 'Imprisonment', 'Mass Heal', 'Meteor Swarm', 'Power Word Heal', 'Power Word Kill',
    'Prismatic Wall', 'Shapechange', 'Storm of Vengeance', 'Time Stop', 'True Polymorph',
    'True Resurrection', 'Weird', 'Wish',
]


def mark_srd_items(apps, schema_editor):
    Item = apps.get_model("items", "Item")
    names = list(SRD_ITEM_NAMES) + [f"Spell Scroll: {n}" for n in SRD_SPELL_NAMES]
    Item.objects.filter(name__in=names, enchantment__isnull=True).update(is_srd=True)


class Migration(migrations.Migration):
    dependencies = [("items", "0026_item_is_srd")]

    operations = [migrations.RunPython(mark_srd_items, migrations.RunPython.noop)]

"""SRD weights for seeded items, and seeded items with no SRD weight.

Sources (official PDFs, read as text):
- SRD 5.2.1 (2024 rules), Equipment chapter, pages 91-100.
- SRD 5.1 (2014 rules), Equipment chapter, pages 64-70. Used for items that come
  from the 2014 kits and that 5.2.1 does not list (Common Clothes, Merchant's
  Scale, Mess kit, Hammer, Piton, Spellbook).

Weights are in pounds. For stacked items, the weight is for the bundle of
``weight_units`` units (e.g., "Arrows" weighs 1 lb per 20 arrows).

``STACKED_SEED_WEIGHTS`` maps each stacked seeded item name to a tuple of
(weight_lb, weight_units). These are the 8 stacked ammunition and gear items
with bundle weights from the SRD 5.2.1. The weight is the total weight of the
bundle, and weight_units is the bundle size. These items also appear in
``shops/gear.py`` and ``starting_equipment/seeding.py`` and must match there.

``STARTING_EQUIPMENT_WEIGHTS`` maps each seeded item name (starting-equipment
class/background items and pack-content items) to its SRD weight. Weights for
names that also appear in ``shops/gear.py`` match that module exactly. Stacked
items (Arrows, Crossbow Bolts) are not listed here; their weight comes from
``STACKED_SEED_WEIGHTS``.

``NO_SRD_WEIGHT`` maps each seeded item that has no SRD weight to a short
reason. Those items stay blank (``weight_hundredth_lb = None``). An item must be
in exactly one of the two dicts: the fresh-club test asserts this.
"""

# name -> (weight_lb, weight_units) for stacked items with bundle weights
# Sources: SRD 5.2.1 Adventuring Gear / Ammunition tables
# Arrows: 1 lb per 20 arrows (SRD 5.2.1, Ammunition)
# Crossbow Bolts: 1.5 lb per 20 bolts (SRD 5.2.1, Ammunition)
# Firearm Bullets: 2 lb per 10 bullets (SRD 5.2.1, Ammunition)
# Sling Bullets: 1.5 lb per 20 bullets (SRD 5.2.1, Ammunition)
# Needles: 1 lb per 50 needles (SRD 5.2.1, Adventuring Gear)
# Caltrops: 2 lb per 20 caltrops (SRD 5.2.1, Adventuring Gear)
# Ball Bearings: 2 lb per 1,000 ball bearings (SRD 5.2.1, Adventuring Gear)
# Spikes, Iron: 5 lb per 10 spikes (SRD 5.2.1, Adventuring Gear)
STACKED_SEED_WEIGHTS: dict[str, tuple[float, int]] = {
    "Arrows": (1.0, 20),
    "Crossbow Bolts": (1.5, 20),
    "Firearm Bullets": (2.0, 10),
    "Sling Bullets": (1.5, 20),
    "Needles": (1.0, 50),
    "Caltrops": (2.0, 20),
    "Ball Bearings": (2.0, 1000),
    "Spikes, Iron": (5.0, 10),
}

# name -> weight in lb (per unit for non-stacked items)
STARTING_EQUIPMENT_WEIGHTS: dict[str, float] = {
    # --- Weapons (SRD 5.2 Weapons table) ---
    "Battleaxe": 4,
    "Club": 2,
    "Dagger": 1,
    "Dart": 0.25,
    "Greatsword": 6,
    "Flail": 2,
    "Greataxe": 7,
    "Handaxe": 2,
    "Javelin": 2,
    "Light Crossbow": 5,
    "Longbow": 2,
    "Longsword": 3,
    "Mace": 4,
    "Quarterstaff": 4,
    "Rapier": 2,
    "Scimitar": 3,
    "Shortbow": 2,
    "Shortsword": 2,
    "Sickle": 2,
    "Spear": 3,
    "Warhammer": 5,
    # --- Armor (SRD 5.2 Armor table) ---
    "Chain Mail": 55,
    "Chain Shirt": 20,
    "Leather Armor": 10,
    "Scale Mail": 45,
    "Shield": 6,
    "Studded Leather Armor": 13,
    "Wooden Shield": 6,
    # --- Adventuring gear (SRD 5.2 Adventuring Gear table) ---
    "Amulet (Holy Symbol)": 1,
    "Backpack": 5,
    "Ball bearings (1,000)": 2,
    "Bedroll": 7,
    "Blanket": 3,
    "Book": 5,
    "Prayers (Book)": 5,
    "History (Book)": 5,
    "Robe": 4,
    "Pouch": 1,
    "Quiver": 1,
    "Healer's Kit": 3,
    "Chest": 25,
    "Component Pouch": 2,
    "Costume": 4,
    "Crowbar": 5,
    "Fine Clothes": 6,
    "Hempen rope (50 ft)": 5,
    "Hooded lantern": 2,
    "Holy Water": 1,
    "Lantern, Bullseye": 2,
    "Lantern, Hooded": 2,
    "Rope": 5,
    "Lamp": 1,
    "Manacles": 6,
    "Map Case": 1,
    "Mess kit": 1,
    "Mirror": 0.5,
    "Oil (flask)": 1,
    "Ration": 2,
    "Scroll Case": 1,
    "Tent": 20,
    "Tinderbox": 1,
    "Torch": 1,
    "Traveler's Clothes": 4,
    "Waterskin": 5,
    # --- Focuses (SRD 5.2.1 Spellcasting Focus tables) ---
    "Crystal (Arcane Focus)": 1,
    "Orb (Arcane Focus)": 3,
    "Rod (Arcane Focus)": 2,
    "Staff (Arcane Focus)": 4,
    "Wand (Arcane Focus)": 1,
    "Staff (Druidic Focus)": 4,
    # --- 2014 kit items (SRD 5.1 page 69) ---
    "Common Clothes": 3,
    "Merchant's Scale": 3,
    # --- Tools (SRD 5.2.1 Tools table) ---
    "Brewer's Supplies (Artisan's Tools)": 9,
    "Calligrapher's Supplies (Artisan's Tools)": 5,
    "Carpenter's Tools (Artisan's Tools)": 6,
    "Disguise Kit": 3,
    "Forgery Kit": 5,
    "Hammer": 3,
    "Herbalism Kit": 3,
    "Leatherworker's Tools (Artisan's Tools)": 5,
    "Mason's Tools (Artisan's Tools)": 8,
    "Navigator's Tools": 2,
    "Potter's Tools (Artisan's Tools)": 3,
    "Piton": 0.25,
    "Smith's Tools (Artisan's Tools)": 8,
    "Spellbook": 3,
    "Tinker's Tools (Artisan's Tools)": 10,
    "Thieves' Tools": 1,
    "Weaver's Tools (Artisan's Tools)": 5,
    "Woodcarver's Tools (Artisan's Tools)": 5,
    # --- Musical instruments (SRD 5.2 Tools table variants) ---
    "Drum (Musical Instrument)": 3,
    "Flute (Musical Instrument)": 1,
    "Horn (Musical Instrument)": 2,
    "Lute (Musical Instrument)": 2,
    "Lyre (Musical Instrument)": 2,
    # --- SRD tools and instruments added 2026-12-22 (SRD 5.2.1 pages 93-94) ---
    "Alchemist's Supplies (Artisan's Tools)": 8,
    "Cartographer's Tools (Artisan's Tools)": 6,
    "Cobbler's Tools (Artisan's Tools)": 5,
    "Cook's Utensils (Artisan's Tools)": 8,
    "Glassblower's Tools (Artisan's Tools)": 5,
    "Jeweler's Tools (Artisan's Tools)": 2,
    "Painter's Supplies (Artisan's Tools)": 5,
    "Bagpipes (Musical Instrument)": 6,
    "Dulcimer (Musical Instrument)": 10,
    "Pan Flute (Musical Instrument)": 2,
    "Shawm (Musical Instrument)": 1,
    "Viol (Musical Instrument)": 1,
    "Poisoner's Kit": 2,
    # --- Packs (pack weight as one unopened item) ---
    "Burglar's Pack": 42,
    "Diplomat's Pack": 39,
    "Dungeoneer's Pack": 55,
    "Entertainer's Pack": 58.5,
    "Explorer's Pack": 55,
    "Priest's Pack": 29,
    "Scholar's Pack": 22,
}

# name -> short reason the item has no SRD weight (kept blank)
NO_SRD_WEIGHT: dict[str, str] = {
    # Focuses: the SRD gives a weight for each, except the mistletoe sprig.
    "Sprig of Mistletoe (Druidic Focus)": "SRD lists weight as '—'",
    # Background items with no SRD entry.
    "Alms box": "not listed in the 2024 SRD gear table",
    "Block of incense": "not listed in the 2024 SRD gear table",
    "Censer": "not listed in the 2024 SRD gear table",
    "Dark Common Clothes": "not listed in the 2024 SRD gear table",
    "Incense (5 sticks)": "not listed in the 2024 SRD gear table",
    "Insignia of Rank": "not listed in the 2024 SRD gear table",
    "Prayer Book": "not listed in the 2024 SRD gear table",
    "Scroll of Pedigree": "not listed in the 2024 SRD gear table",
    "Signet Ring": "not listed in the 2024 SRD gear table",
    "Uniform": "not listed in the 2024 SRD gear table",
    "Vestments": "not listed in the 2024 SRD gear table",
    "Walking Stick": "not listed in the 2024 SRD gear table",
    "Parchment (one sheet)": "SRD lists parchment weight as '—'",
    # Gaming sets: the SRD lists gaming set weight as "—".
    "Three-Dragon Ante (Gaming Set)": "SRD lists gaming set weight as '—'",
    "Dice (Gaming Set)": "SRD lists gaming set weight as '—'",
    "Dragonchess (Gaming Set)": "SRD lists gaming set weight as '—'",
    "Playing Cards (Gaming Set)": "SRD lists gaming set weight as '—'",
    # Pack-content items with no SRD weight.
    "Bell": "SRD lists bell weight as '—'",
    "Candle": "SRD lists candle weight as '—'",
    "Ink (1 oz)": "SRD lists ink weight as '—'",
    "Ink Pen": "SRD lists ink pen weight as '—'",
    "Little bag of sand": "not listed in the 2024 SRD gear table",
    "Paper (one sheet)": "SRD lists paper weight as '—'",
    "Parchment (10 sheets)": "SRD lists parchment weight as '—'",
    "Perfume (vial)": "SRD lists perfume weight as '—'",
    "Sealing Wax": "not listed in the 2024 SRD gear table",
    "Small knife": "not listed in the 2024 SRD gear table",
    "Soap": "not listed in the 2024 SRD gear table",
    "String (10 ft)": "SRD lists string weight as '—'",
}

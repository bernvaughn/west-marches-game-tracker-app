"""SRD weights for seeded items, and seeded items with no SRD weight.

Source: 5e SRD 5.2 (https://5e24srd.com/) — Adventuring Gear, Armor and Weapons
tables, which is the same source ``shops/gear.py`` cites.

Weights are in pounds, per unit for stacked items (Arrows, Crossbow Bolts), so a
bundle of ``value_units`` units weighs ``weight_lb * value_units`` pounds.

``STARTING_EQUIPMENT_WEIGHTS`` maps each seeded item name (starting-equipment
class/background items and pack-content items) to its SRD weight. Weights for
names that also appear in ``shops/gear.py`` match that module exactly — the
general-store value wins on overlap. For example the SRD lists Waterskin at 5 lb
(full) and Manacles at 6 lb, but ``shops/gear.py`` lists them at 1 lb and 2 lb,
so this table uses 1 lb and 2 lb.

``NO_SRD_WEIGHT`` maps each seeded item that has no SRD weight to a short
reason. Those items stay blank (``weight_hundredth_lb = None``). An item must be
in exactly one of the two dicts: the fresh-club test asserts this.

Items that are General-Store only (Barrel, Bucket, Jug, ...) are out of scope:
this table covers the starting-equipment seed only.
"""

# name -> weight in lb (per unit for stacked items)
STARTING_EQUIPMENT_WEIGHTS: dict[str, float] = {
    # --- Weapons (SRD Weapons table) ---
    "Battleaxe": 4,
    "Club": 2,
    "Dagger": 1,
    "Dart": 0.25,
    "Greatsword": 6,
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
    # --- Armor (SRD Armor table) ---
    "Chain Mail": 55,
    "Leather Armor": 10,
    "Scale Mail": 45,
    "Shield": 6,
    "Wooden Shield": 6,
    # --- Adventuring gear (SRD Adventuring Gear table) ---
    "Amulet (Holy Symbol)": 1,
    "Backpack": 5,
    "Ball bearings (1,000)": 2,
    "Bedroll": 7,
    "Blanket": 3,
    "Book": 5,
    "Chest": 25,
    "Component Pouch": 2,
    "Costume": 4,
    "Crowbar": 5,
    "Fine Clothes": 6,
    "Hempen rope (50 ft)": 5,
    "Hooded lantern": 2,
    "Lamp": 1,
    "Manacles": 2,
    "Map Case": 1,
    "Mirror": 0.5,
    "Oil (flask)": 1,
    "Ration": 2,
    "Scroll Case": 1,
    "Tent": 20,
    "Tinderbox": 1,
    "Torch": 1,
    "Traveler's Clothes": 4,
    "Waterskin": 1,
    # --- Ammunition (stacked, per unit) ---
    "Arrows": 0.05,
    "Crossbow Bolts": 0.1,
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
    # Musical instruments are not listed in the SRD gear table.
    "Drum (Musical Instrument)": "not listed in the 2024 SRD gear table",
    "Flute (Musical Instrument)": "not listed in the 2024 SRD gear table",
    "Horn (Musical Instrument)": "not listed in the 2024 SRD gear table",
    "Lute (Musical Instrument)": "not listed in the 2024 SRD gear table",
    "Lyre (Musical Instrument)": "not listed in the 2024 SRD gear table",
    # Focuses: the SRD lists their weight as "varies".
    "Crystal (Arcane Focus)": "SRD lists arcane focus weight as 'varies'",
    "Orb (Arcane Focus)": "SRD lists arcane focus weight as 'varies'",
    "Rod (Arcane Focus)": "SRD lists arcane focus weight as 'varies'",
    "Staff (Arcane Focus)": "SRD lists arcane focus weight as 'varies'",
    "Staff (Druidic Focus)": "SRD lists druidic focus weight as 'varies'",
    "Wand (Arcane Focus)": "SRD lists arcane focus weight as 'varies'",
    # Background items with no SRD entry.
    "Alms box": "not listed in the 2024 SRD gear table",
    "Block of incense": "not listed in the 2024 SRD gear table",
    "Censer": "not listed in the 2024 SRD gear table",
    "Common Clothes": "SRD lists Fine and Traveler's clothes only",
    "Dark Common Clothes": "not listed in the 2024 SRD gear table",
    "Disguise Kit": "not listed in the 2024 SRD gear table",
    "Forgery Kit": "not listed in the 2024 SRD gear table",
    "Herbalism Kit": "not listed in the 2024 SRD gear table",
    "Incense (5 sticks)": "not listed in the 2024 SRD gear table",
    "Insignia of Rank": "not listed in the 2024 SRD gear table",
    "Merchant's Scale": "not listed in the 2024 SRD gear table",
    "Navigator's Tools": "not listed in the 2024 SRD gear table",
    "Prayer Book": "not listed in the 2024 SRD gear table",
    "Scroll of Pedigree": "not listed in the 2024 SRD gear table",
    "Signet Ring": "not listed in the 2024 SRD gear table",
    "Uniform": "not listed in the 2024 SRD gear table",
    "Vestments": "not listed in the 2024 SRD gear table",
    "Walking Stick": "not listed in the 2024 SRD gear table",
    # Artisan's tools and gaming sets are not listed in the SRD gear table.
    "Brewer's Supplies (Artisan's Tools)": "not listed in the 2024 SRD gear table",
    "Calligrapher's Supplies (Artisan's Tools)": "not listed in the 2024 SRD gear table",
    "Carpenter's Tools (Artisan's Tools)": "not listed in the 2024 SRD gear table",
    "Leatherworker's Tools (Artisan's Tools)": "not listed in the 2024 SRD gear table",
    "Mason's Tools (Artisan's Tools)": "not listed in the 2024 SRD gear table",
    "Potter's Tools (Artisan's Tools)": "not listed in the 2024 SRD gear table",
    "Smith's Tools (Artisan's Tools)": "not listed in the 2024 SRD gear table",
    "Tinker's Tools (Artisan's Tools)": "not listed in the 2024 SRD gear table",
    "Weaver's Tools (Artisan's Tools)": "not listed in the 2024 SRD gear table",
    "Woodcarver's Tools (Artisan's Tools)": "not listed in the 2024 SRD gear table",
    "Dice (Gaming Set)": "not listed in the 2024 SRD gear table",
    "Dragonchess (Gaming Set)": "not listed in the 2024 SRD gear table",
    "Playing Cards (Gaming Set)": "not listed in the 2024 SRD gear table",
    # Pack-content items with no SRD weight.
    "Bell": "SRD lists bell weight as '—'",
    "Candle": "SRD lists candle weight as '—'",
    "Hammer": "not listed in the 2024 SRD gear table",
    "Ink (1 oz)": "SRD lists ink weight as '—'",
    "Ink Pen": "SRD lists ink pen weight as '—'",
    "Ink pen": "SRD lists ink pen weight as '—'",
    "Little bag of sand": "not listed in the 2024 SRD gear table",
    "Mess kit": "not listed in the 2024 SRD gear table",
    "Paper (one sheet)": "SRD lists paper weight as '—'",
    "Parchment (10 sheets)": "SRD lists parchment weight as '—'",
    "Perfume (vial)": "SRD lists perfume weight as '—'",
    "Piton": "not listed in the 2024 SRD gear table",
    "Sealing Wax": "not listed in the 2024 SRD gear table",
    "Small knife": "not listed in the 2024 SRD gear table",
    "Soap": "not listed in the 2024 SRD gear table",
    "Spellbook": "not listed in the 2024 SRD gear table",
    "String (10 ft)": "SRD lists string weight as '—'",
    "Thieves' Tools": "not listed in the 2024 SRD gear table",
}

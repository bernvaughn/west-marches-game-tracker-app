from items.containers import validate_container_config

from .models import ClubWeightSettings, Item
from .seed_coin_range import coin_range_fields

# Weights for demo-only items not covered by SRD or gear lists (hundredths of a lb).
# Filled only while blank, so an admin-set weight survives a re-run.
DEMO_WEIGHTS = {
    "Healing potion": 50,  # 0.5 lb per vial
    "Wolf pelt": 200,  # 2.0 lb
    "Moonstone amulet": 10,  # 0.1 lb
    "Parchment": 1,  # 0.01 lb per sheet
    "Hempen cord": 2,  # 0.02 lb per foot
}

# Short card descriptions for demo items. Filled only while blank, so an edit survives a re-run.
DEMO_DESCRIPTIONS = {
    "Rope": "Fifty feet of sturdy hemp rope. It holds one person and is good for climbing.",
    "Healing potion": "A red liquid that glows faintly. Drink it to regain a few hit points.",
    "Empty vial": "A small glass vial with a cork stopper. It can hold one dose of a potion.",
    "Torch": "A wooden torch. It burns for one hour and sheds bright light nearby.",
    "Longsword": "A well-balanced steel blade with a cross guard. A reliable weapon for a fighter.",
    "Wolf pelt": "A thick gray pelt with the head still attached. Furriers pay well for it.",
    "Moonstone amulet": "A pale stone on a silver chain. It feels cold when the moon is out.",
    "Parchment": "A sheet of scraping-smooth parchment for maps, letters and contracts.",
    "Hempen cord": "Thin cord twisted from hemp. Sold by the foot, it ties bundles and snares.",
}

# A demo-only item that the guild retired. No shop, quest or kit uses it.
RETIRED_ITEM = "Faded guild token"

# Demo items that are SRD items. A new club marks them through ``tag_srd_items`` data.
SRD_DEMO_NAMES = {"Rope", "Torch", "Longsword"}

# Demo items that are flagged as not allowed as starting equipment.
NO_STARTING_EQUIPMENT = {"Moonstone amulet"}

ITEMS = [
    ("Rope", 100, "🪢", "standard", "", ""),
    ("Healing potion", 5000, "🧪", "common", "potion", ""),
    ("Empty vial", 5, "🫙", "trivial", "", ""),
    ("Torch", 1, "🔥", "trivial", "", ""),
    ("Longsword", 1500, "🗡️", "fine", "", ""),
    ("Wolf pelt", 200, "🐺", "standard", "", ""),
    (
        "Moonstone amulet",
        25000,
        "🌙",
        "uncommon",
        "wondrous",
        "Cursed: whispers at night, bearer has disadvantage on Wisdom saves.",
    ),
]

# Stacked items for U123-U131 demo (unit_name, value_units: value_cp covers this many units)
STACKED_ITEMS = [
    (
        "Parchment",
        100,
        "📜",
        "trivial",
        "",
        "",
        True,
        "sheet",
        10,
    ),  # 10 sheets = 100 cp
    (
        "Hempen cord",
        100,
        "🧵",
        "trivial",
        "",
        "",
        True,
        "ft",
        50,
    ),  # 50 ft = 100 cp
]


def seed(club):
    for name, value, symbol, rarity, magic_type, gm_details in ITEMS:
        no_starting_equipment = name in NO_STARTING_EQUIPMENT
        item, _ = Item.objects.get_or_create(
            club=club,
            name=name,
            defaults={
                "value_cp": value,
                "symbol": symbol,
                "rarity": rarity,
                "magic_type": magic_type,
                "gm_details": gm_details,
                "no_starting_equipment": no_starting_equipment,
            },
        )
        if not item.symbol:
            item.symbol = symbol
            item.save(update_fields=["symbol"])
        if rarity and not item.rarity:
            item.rarity = rarity
            item.save(update_fields=["rarity"])
        if magic_type and not item.magic_type:
            item.magic_type = magic_type
            item.save(update_fields=["magic_type"])
        if gm_details and not item.gm_details:
            item.gm_details = gm_details
            item.save(update_fields=["gm_details"])

    # retired is a default only, so a club admin's Restore survives a re-run.
    Item.objects.get_or_create(
        club=club,
        name=RETIRED_ITEM,
        defaults={
            "value_cp": 10,
            "symbol": "🪙",
            "rarity": "trivial",
            "retired": True,
            "description": (
                "A brass token of the Lantern-Wrights' Guild. "
                "The guild closed, so no shop takes it now."
            ),
        },
    )

    # Stacked items (is_stacked=True, unit_name, value_units)
    for (
        name,
        value,
        symbol,
        rarity,
        magic_type,
        gm_details,
        is_stacked,
        unit_name,
        value_units,
    ) in STACKED_ITEMS:
        item, _ = Item.objects.get_or_create(
            club=club,
            name=name,
            defaults={
                "value_cp": value,
                "symbol": symbol,
                "rarity": rarity,
                "magic_type": magic_type,
                "gm_details": gm_details,
                "is_stacked": is_stacked,
                "unit_name": unit_name,
                "value_units": value_units,
            },
        )
        # Update stacked fields if they were blank on an existing row
        updated = []
        if item.is_stacked != is_stacked:
            item.is_stacked = is_stacked
            updated.append("is_stacked")
        if not item.unit_name:
            item.unit_name = unit_name
            updated.append("unit_name")
        if item.value_units != value_units:
            item.value_units = value_units
            updated.append("value_units")
        if updated:
            item.save(update_fields=updated)

    # A healing potion leaves an empty vial behind when consumed (filled only
    # while blank, so an admin change survives a re-run).
    potion = Item.objects.filter(club=club, name="Healing potion").first()
    vial = Item.objects.filter(club=club, name="Empty vial").first()
    if potion is not None and vial is not None and potion.leaves_behind_id is None:
        potion.leaves_behind = vial
        potion.leaves_behind_qty = 1
        potion.save(update_fields=["leaves_behind", "leaves_behind_qty"])

    for name, text in DEMO_DESCRIPTIONS.items():
        item = Item.objects.filter(club=club, name=name).first()
        if item is not None and not item.description:
            item.description = text
            item.save(update_fields=["description"])

    Item.objects.filter(club=club, name__in=SRD_DEMO_NAMES, is_srd=False).update(is_srd=True)

    # Fill blank weights on demo items (only while blank).
    for name, weight_hundredths in DEMO_WEIGHTS.items():
        item = Item.objects.filter(club=club, name=name).first()
        if item is not None and item.weight_hundredth_lb is None:
            item.weight_hundredth_lb = weight_hundredths
            item.save(update_fields=["weight_hundredth_lb"])

    # Demo coin bag: Coin purse (5 gp to 50 gp, rounded to 5 gp).
    # Uses get_or_create so an admin-edited range survives a re-run.
    # An existing bag with slots gets no range. An existing bag without slots
    # gets the range only while its range fields are blank.
    coin_bag_defaults = {
        "value_cp": 1500,  # 15 gp typical value
        "symbol": "🪙",
        "rarity": "standard",
        "is_container": True,
        **coin_range_fields(
            {
                "coins_min_cp": 500,  # 5 gp
                "coins_max_cp": 5000,  # 50 gp
                "coins_round_cp": 500,  # 5 gp
            }
        ),
    }
    coin_bag, created = Item.objects.get_or_create(
        club=club,
        name="Coin purse",
        defaults=coin_bag_defaults,
    )
    if not created:
        # Fill blank range on an existing bag without slots.
        if not coin_bag.slots.exists():
            updated = []
            for key in ("coins_min_cp", "coins_max_cp", "coins_round_cp"):
                if getattr(coin_bag, key) is None:
                    setattr(coin_bag, key, coin_bag_defaults[key])
                    updated.append(key)
            if updated:
                coin_bag.save(update_fields=updated)

    # Validate the container config on a created bag.
    if created:
        validate_container_config(coin_bag)

    # Demo club counts coin weight toward carrying weight.
    ClubWeightSettings.objects.get_or_create(
        club=club,
        defaults={"count_coin_weight": True},
    )

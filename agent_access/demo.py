import datetime

from accounts.models import User
from items.models import Item
from player_characters.models import Character
from shops.models import Shop
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentClassEntry,
    StartingEquipmentLevelCoins,
    StartingEquipmentTemplate,
)

from .change_kinds import ChangeInvalid
from .change_kinds.bundle import propose_bundle
from .change_kinds.starting_common import group_level_bands
from .models import AgentConnection, ProposedBatch, ProposedChange, ProposedItem, ProposedLine
from .services import changes as changes_service
from .tokens import create_token, hash_secret

# Local use only. This token must never exist on a hosted site.
DEMO_TOKEN = "wm_demo_local_token_change_me"


def _propose(connection, kind, payload, key, note):
    """Propose a change with an idempotency key; returns (change, created)."""
    return changes_service.propose(
        connection,
        kind,
        payload,
        note=note,
        idempotency_key=f"demo-{key}",
    )


def _seed_starting_equipment(connection, club):
    """Seed one pending demo proposal per starting equipment kind.

    Idempotent: each proposal uses a stable idempotency key, so re-runs add
    nothing. Returns early when the club has no active template or the rows a
    proposal needs are missing.
    """
    template = StartingEquipmentTemplate.objects.for_club(club).filter(is_active=True).first()
    if template is None:
        return

    torch = Item.objects.for_club(club).filter(name="Torch").first()
    healing_potion = Item.objects.for_club(club).filter(name="Healing potion").first()
    if torch is None or healing_potion is None:
        return

    # Coin purse: use as the level-grant bag only if it is a coin bag.
    coin_purse = Item.objects.for_club(club).filter(name="Coin purse").first()
    if coin_purse is not None and not coin_purse.is_coin_bag:
        coin_purse = None

    # 1. starting_class_entry: Barbarian (levels 1-20), current lines plus a Torch x5 line.
    barbarian = (
        StartingEquipmentClassEntry.objects.for_club(club)
        .filter(template=template, class_option__name__iexact="Barbarian")
        .first()
    )
    if barbarian is not None:
        lines = []
        for line in barbarian.lines.order_by("id"):
            line_data = {"item_id": line.item_id, "quantity": line.quantity}
            if line.choice_group:
                line_data["choice_group"] = line.choice_group
            lines.append(line_data)
        lines.append({"item_id": torch.pk, "quantity": 5})
        _propose(
            connection,
            "starting_class_entry",
            {
                "class_name": "Barbarian",
                "min_level": 1,
                "max_level": 20,
                "coins_cp": barbarian.coins_cp,
                "lines": lines,
                "template": template.name,
            },
            "demo-starting-class_entry",
            "Agent proposes the Barbarian starting entry with an added torch.",
        )

    # 2. starting_class_entry_remove: the Wizard entry id. Skip when missing.
    wizard = (
        StartingEquipmentClassEntry.objects.for_club(club)
        .filter(template=template, class_option__name__iexact="Wizard")
        .first()
    )
    if wizard is not None:
        _propose(
            connection,
            "starting_class_entry_remove",
            {"entry_id": wizard.pk},
            "demo-starting-class_entry_remove",
            "Agent proposes removing the Wizard starting entry.",
        )

    # 3. starting_background_entry: Acolyte, coins 15000, Torch and a Healing potion.
    _propose(
        connection,
        "starting_background_entry",
        {
            "template": template.name,
            "background": "Acolyte",
            "coins_cp": 15000,
            "lines": [
                {"item_id": torch.pk, "quantity": 1},
                {"item_id": healing_potion.pk, "quantity": 1},
            ],
        },
        "demo-starting-background_entry",
        "Agent proposes the Acolyte background entry.",
    )

    # 4. starting_background_entry_remove: the Sage entry id. Skip when missing.
    sage = (
        StartingEquipmentBackgroundEntry.objects.for_club(club)
        .filter(template=template, background_option__name__iexact="Sage")
        .first()
    )
    if sage is not None:
        _propose(
            connection,
            "starting_background_entry_remove",
            {"entry_id": sage.pk},
            "demo-starting-background_entry_remove",
            "Agent proposes removing the Sage background entry.",
        )

    # 5. starting_level_grant: the first level band, coins_cp 5000, same bag.
    #    Never cuts a band: the grant covers a whole existing band.
    level_rows = StartingEquipmentLevelCoins.objects.for_club(club).filter(template=template)
    bands = group_level_bands(level_rows)
    if bands:
        first_band = bands[0]
        bag_id = coin_purse.pk if coin_purse is not None else first_band.coin_bag_id
        _propose(
            connection,
            "starting_level_grant",
            {
                "template": template.name,
                "min_level": first_band.min_level,
                "max_level": first_band.max_level,
                "coins_cp": 5000,
                "coin_bag_item_id": bag_id,
            },
            "demo-starting-level_grant",
            "Agent proposes a level grant for the first level band.",
        )

    # 6. starting_level_remove: the last level band.
    if bands:
        last_band = bands[-1]
        _propose(
            connection,
            "starting_level_remove",
            {
                "template": template.name,
                "min_level": last_band.min_level,
                "max_level": last_band.max_level,
            },
            "demo-starting-level_remove",
            "Agent proposes removing the last level band.",
        )

    # 7. starting_magic_entitlement: band 5-10, common x2 and uncommon x1.
    _propose(
        connection,
        "starting_magic_entitlement",
        {
            "template": template.name,
            "min_level": 5,
            "max_level": 10,
            "rarities": [
                {"rarity": "common", "count": 2},
                {"rarity": "uncommon", "count": 1},
            ],
        },
        "demo-starting-magic_entitlement",
        "Agent proposes magic entitlements for levels 5-10.",
    )

    # 8. starting_magic_remove: band 17-20.
    _propose(
        connection,
        "starting_magic_remove",
        {
            "template": template.name,
            "min_level": 17,
            "max_level": 20,
        },
        "demo-starting-magic_remove",
        "Agent proposes removing magic entitlements for levels 17-20.",
    )


def _seed_enchantments(connection, club):
    """Seed one pending demo proposal per enchantment kind, and one stock update.

    Idempotent: each proposal has a stable idempotency key. A proposal is skipped
    when the rows it needs are missing or the server refuses it.
    """
    from items.enchanting import eligible_bases
    from items.models import Enchantment

    def find(pattern):
        return Enchantment.objects.for_club(club).filter(name_pattern=pattern).first()

    def propose(kind, payload, key, note):
        try:
            return _propose(connection, kind, payload, key, note)
        except ChangeInvalid:
            return None

    flame = find("{base} of Warning")
    vicious = find("{base} of Vicious")
    plus_one = find("{base} +1")
    propose(
        "enchantment_create",
        {
            "name_pattern": "{base} of Frost",
            "rarity": "uncommon",
            "flat_cp": 50000,
            "require_all": ["weapon"],
            "description": "Pale frost creeps along the edge.",
            "gm_details": "Secret: the frost is a ghost's grudge.",
        },
        "enchantment-create",
        "Agent proposes a new frost enchantment.",
    )
    if flame is not None:
        propose(
            "enchantment_update",
            {
                "enchantment_id": flame.pk,
                "flat_cp": 60000,
                "description": "A faint chime sounds when danger is near.",
            },
            "enchantment-update",
            "Agent proposes a higher price for the warning enchantment.",
        )
    if vicious is not None:
        propose(
            "enchantment_retire",
            {"enchantment_id": vicious.pk},
            "enchantment-retire",
            "Agent proposes retiring the vicious enchantment.",
        )
    base = eligible_bases(club, plus_one).order_by("name").first() if plus_one else None
    if base is not None:
        propose(
            "enchanted_item_create",
            {"base_item_id": base.pk, "enchantment_id": plus_one.pk},
            "enchanted-item",
            "Agent proposes an enchanted item for the catalogue.",
        )
    shop = Shop.objects.filter(club=club, name="The Rusty Lantern").first()
    if shop is not None and plus_one is not None:
        payload = {
            "shop_id": shop.pk,
            "enchantment_lines": [
                {"action": "add", "enchantment_id": plus_one.pk, "quantity": None}
            ],
        }
        plus_two = find("{base} +2")
        if base is not None and plus_two is not None:
            payload["lines"] = [
                {
                    "action": "add",
                    "base_item_id": base.pk,
                    "enchantment_id": plus_two.pk,
                    "quantity": 1,
                }
            ]
        propose(
            "shop_stock_update",
            payload,
            "stock-enchanter",
            "Agent proposes enchanted stock for the shop.",
        )


def seed(club):
    gm = User.objects.get(email="gm@example.com")
    connection = AgentConnection.objects.filter(token_hash=hash_secret(DEMO_TOKEN)).first()
    if connection is None:
        connection, _ = create_token(gm, club, "Demo agent", secret=DEMO_TOKEN)

    batch, created = ProposedBatch.objects.get_or_create(
        connection=connection,
        idempotency_key="demo-session-1",
        defaults={
            "club": club,
            "user": gm,
            "date": datetime.date.today(),
            "source_notes": "Session 1: the party killed a wolf and found a purse of coins.",
        },
    )
    if created:
        aria = Character.objects.get(club=club, name="Aria Windrunner")
        borin = Character.objects.get(club=club, name="Borin Stonefist")
        pelt = Item.objects.get(club=club, name="Wolf pelt")
        ProposedLine.objects.create(batch=batch, character=aria, item=pelt, quantity=1)
        ProposedLine.objects.create(batch=batch, character=borin, coins=500, note="Purse")

    ProposedItem.objects.get_or_create(
        club=club,
        name="Frost-touched dagger",
        status=ProposedItem.Status.PENDING,
        defaults={
            "connection": connection,
            "value_cp": 3000,
            "description": "A pale dagger, cold to the touch.",
            "gm_details": "Secret: the dagger's frost spreads to the wielder's heart over time.",
        },
    )

    # Seed a proposed change so the review detail page has a demo row.
    # Do not include idempotency_key in the lookup: an existing main-seeded row
    # may have an empty key. Use filter().first() (not get_or_create) to avoid
    # MultipleObjectsReturned when both a keyless main-seeded row and a keyed
    # row from a previous run exist. Adopt any existing row rather than duplicating.
    shop_create = (
        ProposedChange.objects.filter(club=club, connection=connection, kind="shop_create")
        .order_by("-idempotency_key")  # Prefer rows that already have a key
        .first()
    )
    if shop_create is None:
        shop_create = ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind="shop_create",
            idempotency_key="demo-shop-create-wandering-flask",
            payload={
                "name": "The Wandering Flask",
                "description": "A new shop for travelers.",
                "keeper_name": "Marin",
                "keeper_description": "Greets every traveler with a warm smile.",
                "color": "parchment",
                "silhouette": "hooded_trader",
                "building": "general_store",
                "street_position": 0,
                "symbol": "",
                "sell_percent": 100,
                "buy_percent": 50,
            },
            note="Agent proposes a new shop at the crossroads.",
            status=ProposedChange.Status.PENDING,
        )
    elif not shop_create.idempotency_key:
        shop_create.idempotency_key = "demo-shop-create-wandering-flask"
        shop_create.save(update_fields=["idempotency_key"])

    # Additional proposed changes of each kind for the review page.
    # item_create
    item_create, created = _propose(
        connection,
        "item_create",
        {
            "name": "Lantern of Warding",
            "description": "A brass lantern that glows with a soft blue light.",
            "tags": ["Magical", "Light"],
            "details": (
                "Sheds bright light in a 30-foot radius and dim light for an "
                "additional 30 feet. Undead have disadvantage on attack rolls "
                "while in the bright light."
            ),
            "gm_details": "Secret: the lantern's light reveals invisible creatures within 10 feet.",
            "rarity": "uncommon",
            "magic_type": "wondrous",
            "value_cp": 50000,
            "weight_lb": 2.0,
            "is_container": False,
            "is_stacked": False,
            "no_starting_equipment": True,
            "symbol": "🔮",
        },
        "item-create-lantern",
        "Agent proposes a warding lantern for the catalogue.",
    )

    # item_create with a coin bag ("Pouch of Coins"). The item kind may not
    # yet accept the coin keys (S5 write path), so fall back to creating the
    # row directly; the idempotency key keeps the seed idempotent either way.
    pouch_payload = {
        "name": "Pouch of Coins",
        "description": "A small leather pouch that jingles when shaken.",
        "tags": ["Container"],
        "is_container": True,
        "coins_min_cp": 500,
        "coins_max_cp": 5000,
        "coins_round_cp": 25,
        "value_cp": 50,
        "symbol": "💰",
    }
    try:
        _propose(
            connection,
            "item_create",
            pouch_payload,
            "pouch-of-coins",
            "Agent proposes a coin bag for the catalogue.",
        )
    except ChangeInvalid:
        ProposedChange.objects.get_or_create(
            club=club,
            connection=connection,
            idempotency_key="demo-pouch-of-coins",
            defaults={
                "kind": "item_create",
                "payload": pouch_payload,
                "note": "Agent proposes a coin bag for the catalogue.",
                "status": ProposedChange.Status.PENDING,
            },
        )

    # item_update (update Wolf pelt description)
    item_update, created = _propose(
        connection,
        "item_update",
        {
            "name": "Wolf pelt",
            "description": "A thick gray wolf pelt, prized by tanners.",
            "no_starting_equipment": False,
        },
        "item-update-pelt",
        "Agent proposes updating the wolf pelt description.",
    )

    # downtime_action_create
    downtime_create, created = _propose(
        connection,
        "downtime_action_create",
        {
            "name": "Haul cargo at the docks",
            "description": "Spend a day loading and unloading ships. Hard work, steady pay.",
            "cost": 1,
            "start_date": datetime.date.today().isoformat(),
            "end_date": (datetime.date.today() + datetime.timedelta(days=30)).isoformat(),
            "entries": [
                {"label": "Unload crates", "weight": 3, "coins": 50, "items": []},
                {"label": "Secure cargo", "weight": 2, "coins": 75, "items": []},
                {"label": "Negotiate rates", "weight": 1, "coins": 100, "items": []},
            ],
        },
        "downtime-create-haul",
        "Agent proposes a new downtime action at the docks.",
    )

    # shop_stock_update (add Healing potion to The Rusty Lantern)
    lantern = Item.objects.get(club=club, name="Healing potion")
    rusty = Shop.objects.get(club=club, name="The Rusty Lantern")
    stock_update, created = _propose(
        connection,
        "shop_stock_update",
        {
            "shop_id": rusty.pk,
            "lines": [
                {
                    "action": "add",
                    "item_id": lantern.pk,
                    "bundle_units": 1,
                    "quantity": 10,
                    "sell_percent": 100,
                    "buy_percent": 50,
                }
            ],
        },
        "stock-update-rusty-potion",
        "Agent proposes adding healing potions to The Rusty Lantern.",
    )

    # quest_create (Torches needed for the town watch; requires Torch, rewards a Healing potion)
    torch = Item.objects.get(club=club, name="Torch")
    healing_potion = Item.objects.get(club=club, name="Healing potion")
    today = datetime.date.today()
    _propose(
        connection,
        "quest_create",
        {
            "name": "Wolves on the Ridge",
            "description": "Wolves have been sighted on the ridge north of town. "
            "Clear them out and bring back proof.",
            "start_date": today.isoformat(),
            "end_date": (today + datetime.timedelta(days=14)).isoformat(),
            "max_completions": 3,
            "max_per_character": 1,
            "requirements": [{"item_id": torch.pk, "quantity": 5}],
            "rewards": [{"item_id": healing_potion.pk, "quantity": 2}],
        },
        "demo-quest-create-wolves",
        "Agent proposes a wolf-hunting quest for the town watch.",
    )

    # rotation_create (a summer season rotation for The Rusty Lantern, after today)
    _propose(
        connection,
        "rotation_create",
        {
            "name": "Summer season",
            "start_date": (today + datetime.timedelta(days=1)).isoformat(),
            "end_date": (today + datetime.timedelta(days=45)).isoformat(),
            "shops": [{"shop_id": rusty.pk}],
        },
        "demo-rotation-create-summer",
        "Agent proposes a summer season rotation for The Rusty Lantern.",
    )

    # feature_request - capture fr_created separately (not from propose_bundle)
    feature_request, fr_created = _propose(
        connection,
        "feature_request",
        {
            "text": "Please add a 'Roll for random encounter' button to the GM dashboard.",
            "related_tool": "get_downtime_action",
        },
        "feature-request-encounter",
        "Agent requests a random encounter button.",
    )

    # bundle: new item + stock line in a new shop using item_ref and shop_ref
    bundle_change, created = propose_bundle(
        connection,
        [
            {
                "temp_id": "$item1",
                "kind": "item_create",
                "payload": {
                    "name": "Potion of Water Breathing",
                    "description": "A cloudy green liquid that smells of the sea.",
                    "tags": ["Magical", "Potion"],
                    "details": (
                        "You can breathe underwater for 24 hours after you drink this potion."
                    ),
                    "gm_details": "",
                    "rarity": "uncommon",
                    "magic_type": "potion",
                    "value_cp": 20000,
                    "weight_lb": 0.5,
                    "is_container": False,
                    "is_stacked": False,
                    "symbol": "🌊",
                },
            },
            {
                "temp_id": "$shop1",
                "kind": "shop_create",
                "payload": {
                    "name": "The Wandering Flask",
                    "description": "A new shop for travelers.",
                    "keeper_name": "Marin",
                    "keeper_description": "Greets every traveler with a warm smile.",
                    "color": "parchment",
                    "silhouette": "hooded_trader",
                    "building": "general_store",
                    "street_position": 0,
                    "symbol": "",
                    "sell_percent": 100,
                    "buy_percent": 50,
                },
            },
            {
                "temp_id": "$stock1",
                "kind": "shop_stock_update",
                "payload": {
                    "shop_ref": "$shop1",
                    "lines": [
                        {
                            "action": "add",
                            "item_ref": "$item1",
                            "bundle_units": 1,
                            "quantity": 5,
                            "sell_percent": 100,
                            "buy_percent": 50,
                        }
                    ],
                },
            },
        ],
        name="Demo bundle: potion and shop",
        note="Agent proposes a bundle with a new item, a new shop, and a stock line.",
        idempotency_key="demo-bundle",
    )

    # Approve one (feature_request) and reject one (item_retire of Torch)
    # Only decide when just created to avoid errors on re-runs.
    if fr_created:
        changes_service.approve(feature_request, gm)

    # Create an item_retire proposal for Torch, then reject it
    item_retire, retire_created = _propose(
        connection,
        "item_retire",
        {"name": "Torch"},
        "item-retire-torch",
        "Agent proposes retiring the Torch item.",
    )
    if retire_created:
        changes_service.reject(
            item_retire,
            gm,
            "Torches are essential adventuring gear; keep them in the catalogue.",
        )

    # A pending retire with a replacement: copies of one item become another.
    _propose(
        connection,
        "item_retire",
        {"name": "Wolf pelt", "replace_with": {"name": "Torch"}},
        "item-retire-replace",
        "Agent proposes folding the Wolf pelt into Torch; every copy would be swapped.",
    )

    # Starting equipment demo proposals: one pending proposal per kind.
    _seed_starting_equipment(connection, club)

    _seed_enchantments(connection, club)

    _seed_map_and_loot(connection, club)


def _seed_map_and_loot(connection, club):
    """Seed one pending proposal each for a loot parcel, a map location and a tile visit."""
    from map.models import HexMap, Location

    hex_map = HexMap.objects.filter(club=club, name="The Marches").first()
    shrine = Location.objects.filter(tile__map__club=club, name="Sunken Shrine").first()
    potion = Item.objects.for_club(club).filter(name="Healing potion").first()
    aria = Character.objects.filter(club=club, name="Aria Windrunner").first()
    borin = Character.objects.filter(club=club, name="Borin Stonefist").first()
    if potion is not None and shrine is not None:
        _propose(
            connection,
            "parcel_create",
            {
                "name": "Shrine offering",
                "kind": "each",
                "one_time": False,
                "coins": 300,
                "lines": [{"item_id": potion.pk, "quantity": 1}],
                "location_id": shrine.pk,
            },
            "parcel-create-shrine",
            "Agent proposes a loot parcel for the offerings left at the Sunken Shrine.",
        )
    if hex_map is None:
        return
    _propose(
        connection,
        "location_create",
        {
            "map_id": hex_map.pk,
            "q": -1,
            "r": 1,
            "name": "Fisher's Hut",
            "target_band": "1-2",
            "player_notes": "A leaning hut by the water. Nets dry on the roof.",
            "gm_notes": "The fisher sells rumors for a silver piece.",
        },
        "location-create-fisher-hut",
        "Agent proposes a new location where the party camped.",
    )
    if aria is not None and borin is not None:
        _propose(
            connection,
            "tile_visits",
            {
                "map_id": hex_map.pk,
                "q": 1,
                "r": -1,
                "character_ids": [aria.pk, borin.pk],
                "date": datetime.date.today().isoformat(),
            },
            "tile-visits-forest",
            "Agent records that Aria and Borin crossed the forest tile.",
        )

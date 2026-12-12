import datetime

from accounts.models import User
from items.models import Item
from player_characters.models import Character
from shops.models import Shop

from .change_kinds import ChangeInvalid
from .change_kinds.bundle import propose_bundle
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
                "description": "A new shop for travellers.",
                "keeper_name": "Marin",
                "keeper_description": "Greets every traveller with a warm smile.",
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
            "traits": "Magical, Light",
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
        "traits": "Container",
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
            "description": "A thick grey wolf pelt, prized by tanners.",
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
                    "name": "Potion of Climbing",
                    "description": "A shimmering silver liquid.",
                    "traits": "Magical, Potion",
                    "details": (
                        "For 1 hour, you gain a climbing speed equal to your "
                        "walking speed and advantage on Athletics checks to climb."
                    ),
                    "gm_details": "",
                    "rarity": "common",
                    "magic_type": "potion",
                    "value_cp": 20000,
                    "weight_lb": 0.5,
                    "is_container": False,
                    "is_stacked": False,
                    "symbol": "🧗",
                },
            },
            {
                "temp_id": "$shop1",
                "kind": "shop_create",
                "payload": {
                    "name": "The Wandering Flask",
                    "description": "A new shop for travellers.",
                    "keeper_name": "Marin",
                    "keeper_description": "Greets every traveller with a warm smile.",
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

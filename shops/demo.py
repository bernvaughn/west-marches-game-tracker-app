from datetime import date, timedelta

from django.contrib.contenttypes.models import ContentType
from django.utils import timezone

from items.models import Enchantment, Item, ItemTag
from player_characters.models import Character

from .department_seed import seed_general_store_departments
from .models import (
    FavoriteShop,
    Rotation,
    Shop,
    ShopBuyEntry,
    ShopBuyTagEntry,
    ShopEnchantment,
    ShopStock,
)
from .seeding import seed_default_general_store


def _shop(club, name, keeper, stock, rotation_name, open_date, close_date, look):
    shop, created = Shop.objects.get_or_create(
        club=club, name=name, defaults={"keeper_name": keeper, **look}
    )
    # Shops seeded before silhouettes existed still hold the default: give them theirs.
    if not created and shop.silhouette == Shop.Silhouette.HOODED_TRADER and "silhouette" in look:
        shop.silhouette = look["silhouette"]
        shop.save(update_fields=["silhouette"])
    # Same for the street: shops still on the defaults take their building and place.
    if not created and shop.building == Shop.Building.GENERAL_STORE and shop.street_position == 0:
        shop.building = look.get("building", shop.building)
        shop.street_position = look.get("street_position", 0)
        shop.save(update_fields=["building", "street_position"])
    if not shop.description and look.get("description"):
        shop.description = look["description"]
        shop.save(update_fields=["description"])
    for item_name, qty, bundle in stock:
        item = Item.objects.get(club=club, name=item_name)
        ShopStock.objects.get_or_create(
            shop=shop, item=item, bundle_units=bundle, defaults={"quantity": qty}
        )
    rotation, _ = Rotation.objects.get_or_create(
        club=club,
        name=rotation_name,
        defaults={"open_date": open_date, "close_date": close_date},
    )
    rotation.shops.add(shop)


def seed(club):
    # Seed the General Store first so it sits at street position 0.
    seed_default_general_store(club)
    seed_general_store_departments(club)

    today = timezone.localdate()
    _shop(
        club,
        "The Rusty Lantern",
        "Old Marta",
        [
            ("Rope", None, 1),
            ("Torch", None, 1),
            ("Longsword", 2, 1),
            ("Parchment", None, 10),  # bundle of 10 sheets, unlimited
            ("Hempen cord", 4, 50),  # bundle of 50 ft, qty 4
        ],
        "Always open",
        date(2026, 1, 1),
        None,
        {
            "description": (
                "A warm inn at the head of the street. Marta sells rope, torches and the odd blade."
            ),
            "keeper_description": "A broad woman with flour-dusted hands and a sharp eye for coin.",
            "color": "ember",
            "silhouette": "burly_innkeeper",
            "symbol": "🏮",
            "building": "inn",
            "street_position": 1,
        },
    )
    _shop(
        club,
        "Wandering Caravan",
        "Zahra",
        [("Healing potion", 3, 1), ("Moonstone amulet", 1, 1)],
        "This week",
        today - timedelta(days=3),
        today + timedelta(days=4),
        {
            "description": (
                "A caravan of striped tents that rolls in for a week at a time, "
                "heavy with potions and charms."
            ),
            "keeper_description": "A veiled trader who arrives with the dust and leaves by dawn.",
            "color": "violet",
            "silhouette": "veiled_merchant",
            "symbol": "🐪",
            "building": "tent",
            "street_position": 2,
        },
    )

    _seed_buy_list_and_enchanting(club)
    _seed_keeper_lines(club)
    _seed_favorite_shop(club)


def _seed_buy_list_and_enchanting(club):
    """The Wandering Caravan buys only a short list and offers two enchantments."""
    shop = Shop.objects.filter(club=club, name="Wandering Caravan").first()
    if shop is None:
        return
    if shop.buy_mode == Shop.BuyMode.EVERYTHING:
        shop.buy_mode = Shop.BuyMode.WHITELIST
        shop.save(update_fields=["buy_mode"])
    potion = Item.objects.filter(club=club, name="Healing potion").first()
    if potion is not None:
        ShopBuyEntry.objects.get_or_create(shop=shop, item=potion, defaults={"buy_percent": 60})
    # Torch stays on the list so a junk-marked torch can still be sold here (sell-junk page).
    torch = Item.objects.filter(club=club, name="Torch").first()
    if torch is not None:
        ShopBuyEntry.objects.get_or_create(shop=shop, item=torch, defaults={"buy_percent": 50})
    tag = ItemTag.objects.filter(club=club, name__iexact="weapon").first()
    if tag is not None:
        ShopBuyTagEntry.objects.get_or_create(shop=shop, tag=tag, defaults={"buy_percent": 40})
    for pattern, quantity in (("{base} +1", 2), ("{base} of Warning", None)):
        enchantment = Enchantment.objects.filter(club=club, name_pattern=pattern).first()
        if enchantment is not None:
            ShopEnchantment.objects.get_or_create(
                shop=shop, enchantment=enchantment, defaults={"quantity": quantity}
            )


def _seed_keeper_lines(club):
    """Old Marta greets a new and a returning customer in her own words, while blank."""
    shop = Shop.objects.filter(club=club, name="The Rusty Lantern").first()
    if shop is None:
        return
    changed = []
    if not shop.lines_first:
        shop.lines_first = "Mind the step, traveller. {keeper} keeps the fire lit."
        changed.append("lines_first")
    if not shop.lines_return:
        shop.lines_return = "You again! Sit down, the stew is hot."
        changed.append("lines_return")
    if changed:
        shop.save(update_fields=changed)


def _seed_favorite_shop(club):
    """Aria favorites The Rusty Lantern. Idempotent via get_or_create."""
    aria = Character.objects.filter(club=club, name="Aria Windrunner").first()
    shop = Shop.objects.filter(club=club, name="The Rusty Lantern").first()
    if aria is None or shop is None:
        return
    content_type = ContentType.objects.get_for_model(Shop)
    FavoriteShop.objects.get_or_create(character=aria, content_type=content_type, object_id=shop.pk)

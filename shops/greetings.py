"""Pick the greeting a shopkeeper shows in the shop banner (U528)."""

import random
from dataclasses import dataclass

from django.utils import timezone

from play_sessions.core import to_club_local
from shops.models import ShopEnchantment, ShopStock, ShopVisit

LOW_STOCK_AT = 3
CASES = ("sale", "low_stock", "return", "first")
FIELDS = {
    "sale": "lines_sale",
    "low_stock": "lines_low_stock",
    "return": "lines_return",
    "first": "lines_first",
}
KEEPER = "{keeper}"
BUILT_IN = {
    "sale": (
        "Pleasure doing business. Come back soon.",
        "A fine choice, if I may say so. This is {keeper}, always at your service.",
        "Coin well spent. {keeper} thanks you.",
        "That is settled, then. Anything else catch your eye?",
    ),
    "low_stock": (
        "Stock is running thin. Do not wait too long.",
        "Some of my shelves are nearly bare. {keeper} will not restock soon.",
        "Only a few of some wares are left. Choose quickly.",
        "I have just a handful of some goods left. Look sharp.",
    ),
    "return": (
        "Back again? Welcome back.",
        "Good to see you again. {keeper} remembers a good customer.",
        "Ah, a familiar face. Look around.",
        "You return. Let me show you what is new.",
    ),
    "first": (
        "Welcome, traveller. Look around.",
        "Come in, come in. {keeper} has wares for every road.",
        "A new face. Welcome to my shop.",
        "Greetings. Take your time and browse.",
    ),
}


@dataclass(frozen=True)
class Greeting:
    case: str
    text: str
    keeper: str


def sale_key(shop, character):
    return f"wm_shop_sale_{shop.pk}_{character.pk}"


def mark_sale(request, shop, character):
    if character is not None:
        request.session[sale_key(shop, character)] = True


def is_low_stock(shop):
    for model, retired in ((ShopStock, "item__retired"), (ShopEnchantment, "enchantment__retired")):
        rows = model.objects.filter(
            shop=shop, quantity__gte=1, quantity__lte=LOW_STOCK_AT, **{retired: False}
        )
        if rows.exists():
            return True
    return False


def club_today(club):
    return to_club_local(club, timezone.now()).date()


def is_return_visit(shop, character, today):
    visit = ShopVisit.objects.filter(character=character, shop=shop).first()
    if visit is None:
        return False
    return to_club_local(shop.club, visit.first_seen).date() < today


def pick_case(*, sold, low, returning):
    if sold:
        return "sale"
    if low:
        return "low_stock"
    if returning:
        return "return"
    return "first"


def pick_line(shop, case, character, today):
    rows = [ln.strip() for ln in getattr(shop, FIELDS[case]).splitlines() if ln.strip()]
    keeper = shop.keeper_name or "the shopkeeper"
    if not rows:
        rows = [ln.replace(KEEPER, keeper) for ln in BUILT_IN[case]]
    seed = f"{shop.pk}:{character.pk if character else 0}:{today.isoformat()}:{case}"
    return random.Random(seed).choice(rows)


def record_visit(shop, character):
    if character is not None:
        now = timezone.now()
        if not ShopVisit.objects.filter(character=character, shop=shop).update(last_seen=now):
            ShopVisit.objects.create(character=character, shop=shop, last_seen=now)


def greeting_for(request, shop, character, *, consume=True):
    """Return the greeting. Without a character it is a first-visit line, with no reads."""
    today = club_today(shop.club)
    keeper = shop.keeper_name or "The shopkeeper"
    if character is None:
        return Greeting("first", pick_line(shop, "first", None, today), keeper)
    key = sale_key(shop, character)
    sold = bool(request.session.pop(key, False) if consume else request.session.get(key))
    case = pick_case(
        sold=sold,
        low=is_low_stock(shop),
        returning=is_return_visit(shop, character, today),
    )
    return Greeting(case, pick_line(shop, case, character, today), keeper)

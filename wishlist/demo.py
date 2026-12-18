"""Demo data for wishlist. Safe to run more than once."""

from items.models import Item
from player_characters.models import Character

from .services import set_wish

WISHES = ("Moonstone amulet", "Empty vial")


def seed(club):
    aria = Character.objects.filter(club=club, name="Aria Windrunner").first()
    if aria is None:
        return
    for name in WISHES:
        item = Item.objects.filter(club=club, name=name).first()
        if item is not None:
            set_wish(aria, item, True)

"""Favorite items: a character's favorite items in their inventory.

One row per character and item, never per unit in a stack. The row is kept
when the item leaves the inventory, so the favorite hides and returns with
the item. Never touches the ledger or the item catalogue.
"""

from .models import FavoriteItem


class FavoriteError(Exception):
    pass


def favorite_item_ids(character):
    """Return a set of item_pks that are favorites for the character."""
    return set(FavoriteItem.objects.filter(character=character).values_list("item_id", flat=True))


def set_favorite(character, item, favorite: bool):
    """Add or clear a favorite. Idempotent."""
    if item.club_id != character.club_id:
        raise FavoriteError("This item is not in the character's club.")
    if favorite:
        FavoriteItem.objects.get_or_create(character=character, item=item)
    else:
        FavoriteItem.objects.filter(character=character, item=item).delete()
    return favorite

"""Wishlist services."""

from .models import WishlistEntry


class WishError(Exception):
    pass


def wished_item_ids(character):
    """Return a set of item_pks that are wishes for the character."""
    return set(
        WishlistEntry.objects.filter(character=character).values_list("item_id", flat=True)
    )


def set_wish(character, item, wished: bool):
    """Add or clear a wish. Idempotent."""
    if item.club_id != character.club_id:
        raise WishError("This item is not in the character's club.")
    if item.retired:
        raise WishError("Cannot wish for a retired item.")
    if wished:
        WishlistEntry.objects.get_or_create(character=character, item=item)
    else:
        WishlistEntry.objects.filter(character=character, item=item).delete()
    return wished
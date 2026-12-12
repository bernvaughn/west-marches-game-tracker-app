"""Template tags for wishlist star rendering."""

from django import template

from player_characters.selection import selected_character
from wishlist.services import wished_item_ids

register = template.Library()


@register.inclusion_tag("wishlist/_star.html", takes_context=True)
def wishlist_star(context, item, next_url=None, label=False):
    """Render a star button for an item.

    Args:
        context: Template context (provides request and selected_character)
        item: The item to show the star for
        next_url: Optional URL to redirect to after toggling (non-HTMX)
        label: Whether to show text label on item page
    """
    request = context.get("request")
    if not request:
        return {"show_form": False}

    character = context.get("selected_character")
    if character is None:
        character = selected_character(request)

    # Check if character can buy (alive, not archived)
    from player_characters.life import can_buy

    if not character or not can_buy(character):
        return {"show_form": False}

    # Cache wished item IDs on the request to avoid N+1 queries
    if not hasattr(request, "_wish_ids"):
        request._wish_ids = wished_item_ids(character)

    is_wished = item.pk in request._wish_ids

    # Build next_url if not provided (defaults to current page)
    if next_url is None and request:
        next_url = request.get_full_path()

    return {
        "show_form": True,
        "item": item,
        "is_wished": is_wished,
        "next_url": next_url,
        "label": label,
        "club": request.club,
        "character": character,
    }

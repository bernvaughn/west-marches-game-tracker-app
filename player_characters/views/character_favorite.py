"""Favorite item toggle (U122 pattern): star/unstar an item in a character's inventory.

Only someone who can act for the character (owner, GM, club admin, site admin) can
toggle. The mark stays if the item leaves and comes back.
"""

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from accounts.htmx import htmx_or_redirect
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from items.models import Item
from ledger.services import item_quantities

from ..access import require_inventory_access
from ..favorites import FavoriteError, set_favorite
from ..models import Character


@club_member_required
@require_POST
def favorite(request, club_slug, pk, item_pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    item = club_get_object_or_404(request, Item, pk=item_pk)
    require_inventory_access(request.user, character)

    # Character must own at least 1 of the item
    owned = item_quantities(character).get(item.pk, 0)
    if owned < 1:
        raise Http404("The character owns none of this item.")

    sheet = redirect("characters:detail", club_slug=club_slug, pk=character.pk)
    sheet_url = sheet.url + "?tab=inventory#sheet-inventory"

    # Read the wanted state from POST so a double click cannot flip the wrong way
    wanted = request.POST.get("favorite") == "1"

    try:
        set_favorite(character, item, wanted)
    except FavoriteError as exc:
        messages.error(request, str(exc))
    else:
        if wanted:
            messages.success(request, f"Starred {item.name}.")
        else:
            messages.success(request, f"Unstarred {item.name}.")

    return htmx_or_redirect(request, sheet_url)

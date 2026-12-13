"""Consumable quick-consume view for dashboard."""

from django.http import Http404
from django.urls import reverse

from accounts.dashboard_providers import is_consumable
from accounts.views.dashboard_base import DashboardHTMXView
from items.models import Item
from ledger.services import available_items
from player_characters.forms_consume import PlayerConsumeForm


class ConsumableConsumeView(DashboardHTMXView):
    """HTMX partial endpoint for the consumable confirm modal.

    GET: renders the _consume_confirm.html modal. The confirm form posts to
    characters:player_consume directly, so this endpoint only allows GET (POST
    is not implemented here and returns 405).
    """

    http_method_names = ["get"]

    def get(self, request, club_slug, item_pk):
        character = self.get_character_or_404(request)
        item = self.get_club_object_or_404(request, Item, pk=item_pk)

        # Verify character owns this item
        available = available_items(character).get(item.pk, 0)
        if available < 1:
            raise Http404("The character has none of this item available.")

        # Check if item is actually consumable
        if not is_consumable(item):
            raise Http404("This item is not a consumable.")

        # Build form for GET request (item-aware, so the keep-leftover box shows)
        form = PlayerConsumeForm(item=item, available=available)
        ctx = {
            "character": character,
            "item": item,
            "available": available,
            "form": form,
            "confirm_url": reverse(
                "characters:player_consume",
                args=[request.club.slug, character.pk, item.pk],
            ),
        }
        return self.htmx_modal_response(request, "accounts/modals/_consume_confirm.html", ctx)

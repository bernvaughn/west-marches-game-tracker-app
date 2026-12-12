"""Wishlist toggle view."""

from django.contrib import messages
from django.http import HttpResponse, HttpResponseForbidden, HttpResponseRedirect
from django.shortcuts import redirect
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from accounts.htmx import is_htmx, set_hx_headers
from accounts.mixins import CharacterContextMixin, ClubContextMixin, ClubScopedMixin
from accounts.permissions import club_member_required
from items.models import Item
from player_characters.life import can_buy
from player_characters.selection import selected_character

from .services import WishError, set_wish


@method_decorator(club_member_required, name="dispatch")
class WishToggleView(ClubScopedMixin, CharacterContextMixin, ClubContextMixin, View):
    """Toggle wish for an item via POST (works with and without JavaScript)."""

    def post(self, request, club_slug, item_pk):
        character = selected_character(request)
        if not character or not can_buy(character):
            return HttpResponseForbidden("Cannot wish for this character.")

        item = self.get_club_object_or_404(Item, pk=item_pk)

        # Toggle wish
        try:
            wanted = request.POST.get("wish") == "1"
            set_wish(character, item, wanted)
        except WishError as exc:
            if is_htmx(request):
                response = HttpResponse(status=400)
                return set_hx_headers(
                    response,
                    trigger={"toast": {"message": str(exc), "type": "error"}},
                )
            messages.error(request, str(exc))
            return redirect("items:detail", club_slug=club_slug, pk=item_pk)

        message = (
            f"Added {item.name} to wish list." if wanted else f"Removed {item.name} from wish list."
        )

        # Handle HTMX request
        if is_htmx(request):
            # Re-render the star partial
            next_url = request.POST.get("next", request.get_full_path())
            label = request.POST.get("label") == "1"
            context = {
                "show_form": True,
                "item": item,
                "is_wished": wanted,
                "club": self.club,
                "character": character,
                "next_url": next_url,
                "label": label,
            }
            response = render(request, "wishlist/_star.html", context)
            return set_hx_headers(
                response,
                trigger={"toast": {"message": message, "type": "success"}},
            )

        # Normal POST - redirect with messages
        messages.success(request, message)
        next_url = request.POST.get("next")
        if next_url and url_has_allowed_host_and_scheme(
            next_url, allowed_hosts={request.get_host()}
        ):
            return HttpResponseRedirect(next_url)

        return redirect("items:detail", club_slug=club_slug, pk=item_pk)


def render(request, template_name, context=None, status=200):
    """Render template with request context."""
    from django.template.loader import render_to_string

    return HttpResponse(render_to_string(template_name, context, request=request), status=status)

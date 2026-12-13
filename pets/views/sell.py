"""View for the sell slice (U281)."""

from django.contrib import messages
from django.shortcuts import redirect, render

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404

from ..models import Pet
from ..permissions import SaleRefused, owner_can_act
from ..pricing import sale_quote
from ..services import sell_pet


@club_member_required
def sell(request, club_slug, pet_id):
    """
    Handle GET (show modal/page) and POST (sell) for selling a pet.

    GET: Render the sell confirmation view.
    POST: Attempt to sell the pet; on success, redirect or show success message.
          On SaleRefused, re-render with error.
    """
    pet = club_get_object_or_404(request, Pet, pk=pet_id)

    if request.method == "POST":
        if not owner_can_act(request.user, pet):
            # This should not happen due to @club_member_required and owner_can_act,
            # but we handle it defensively.
            messages.error(request, "You are not authorized to sell this pet.")
            ctx = {"pet": pet, "quote": None, "club_slug": club_slug}
            return render(request, "pets/sell.html", ctx)

        try:
            sell_pet(pet, request.user)
            messages.success(request, "Pet sold successfully.")
            # If HTMX, the template will handle the redirect target.
            # Otherwise, redirect to corral.
            if request.headers.get("x-hx-request"):
                ctx = {"pet": pet, "quote": None, "club_slug": club_slug}
                return render(request, "pets/_sell_confirm.html", ctx)
            else:
                return redirect("pets:corral")
        except SaleRefused as exc:
            messages.error(request, str(exc))
            # Re-render with the error message
        except Exception:
            # Unexpected error - log and show generic message
            messages.error(request, "An unexpected error occurred while selling the pet.")
            # Re-render the page
        ctx = {
            "pet": pet,
            "quote": sale_quote(pet, pet.character.club),
            "club_slug": club_slug,
        }
        return render(request, "pets/sell.html", ctx)

    # GET request
    quote = sale_quote(pet, pet.character.club)
    ctx = {"pet": pet, "quote": quote, "club_slug": club_slug}
    return render(request, "pets/sell.html", ctx)

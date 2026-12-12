"""Views for spell scroll import."""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import redirect, render
from django.views import View
from django.utils.decorators import method_decorator

from accounts.permissions import club_admin_required
from . import spell_scrolls
from items.models import Item, ItemTag
from items.rarety import Rarity
from items.magic_types import MagicType, MagicTypeChoices


@method_decorator(club_admin_required, name="dispatch")
class SpellScrollView(View):
    """View for spell scroll import."""

    def get(self, request, club_slug):
        """Render the spell scroll import form."""
        is_admin = self.is_club_admin(request.user, request.club)
        if not is_admin:
            return redirect("items:index")  # Or return 403

        # Get default levels (0-3) and prices
        default_levels = spell_scrolls.DEFAULT_LEVELS
        default_prices = [
            spell_scrolls.LEVEL_DEFAULTS[0].default_gp * 100,
            spell_scrolls.LEVEL_DEFAULTS[1].default_gp * 100,
            spell_scrolls.LEVEL_DEFAULTS[2].default_gp * 100,
            spell_scrolls.LEVEL_DEFAULTS[3].default_gp * 100,
        ]

        context = {
            "levels": default_levels,
            "prices": default_prices,
            "club_slug": club_slug,
        }
        return render(request, "items/spell_scrolls.html", context)

    def post(self, request, club_slug):
        """Handle form submission."""
        is_admin = self.is_club_admin(request.user, request.club)
        if not is_admin:
            return redirect("items:index")  # Or return 403

        form = SpellScrollImportForm(request.POST)
        if not form.is_valid():
            # Re-render form with errors
            context = {
                "form": form,
                "club_slug": club_slug,
            }
            return render(request, "items/spell_scrolls.html", context)

        # Get selected levels and prices
        levels = form.cleaned_data["levels"]
        prices_cp = form.get_prices_cp()

        # Validate that we have prices for selected levels
        for level in levels:
            if prices_cp[level] is None:
                raise ValidationError(f"Price for level {level} is required.")

        # Import spell scrolls
        result = spell_scrolls.import_spell_scrolls(request.club, levels, prices_cp)

        # Show success message
        messages.success(
            request,
            f"Added {result.added} spell scrolls. Skipped {result.skipped_existing} that already exist.",
        )

        # Redirect to items index filtered by "spell scroll" tag
        spell_scroll_tag = ItemTag.objects.filter(club=request.club, name="spell scroll").first()
        if spell_scroll_tag:
            return redirect(f"items/index/?tag={spell_scroll_tag.id}")
        else:
            return redirect("items:index")

    def is_club_admin(self, user, club):
        """Check if user is admin of the club."""
        try:
            return club_admin_required(user, club)
        except ValidationError:
            return False
"""Wishlist dashboard provider."""

from django.db import models
from django.urls import reverse

from accounts.dashboard_providers import BaseDashboardProvider
from core.request_memo import memo
from play_sessions.core import club_today
from player_characters.life import buy_block_reason, can_buy
from player_characters.sheet import coin_summary
from shops.models import ShopStock
from shops.services import open_shops, sell_price

from .models import WishlistEntry


def meter_parts(have_cp, price_cp):
    """Return the meter amount and unit, like ('31 of 50', 'gp')."""
    if price_cp >= 100:
        return f"{have_cp / 100:g} of {price_cp / 100:g}", "gp"
    elif price_cp >= 10:
        return f"{have_cp / 10:g} of {price_cp / 10:g}", "sp"
    return f"{have_cp} of {price_cp}", "cp"


def format_meter_text(have_cp, price_cp):
    """Format meter text like '31 of 50 gp' or '5 of 10 sp' or '50 of 100 cp'.

    - Price >= 100 cp: gp with :g formatting
    - Price 10-99 cp: sp
    - Price < 10 cp: cp
    """
    amount, unit = meter_parts(have_cp, price_cp)
    return f"{amount} {unit}"


class WishlistDashboardProvider(BaseDashboardProvider):
    """Dashboard card showing wished items with savings meter and buy links."""

    key = "wishlist"
    order = 9
    template = "wishlist/_dashboard_wishlist.html"

    def _wish_rows(self, request, club, character):
        """The character's wishes, retired items left out. One query for each request.

        The dashboard shows the viewer's own selected character, so the club scope
        gives the same rows as the viewer scope and spares its membership lookups.
        """
        key = ("wishlist_rows", club.pk, character.pk, request.user.pk)
        return memo(
            key,
            lambda: list(
                WishlistEntry.objects.for_club(club)
                .filter(character=character)
                .select_related("item")
                .exclude(item__retired=True)
            ),
        )

    def should_show(self, request, club, character, membership):
        """Show when character exists, is not archived, and has at least one wish."""
        if character is None or character.is_archived:
            return False
        return bool(self._wish_rows(request, club, character))

    def get_context(self, request, club, character, membership):
        today = club_today(club)

        wishes = self._wish_rows(request, club, character)
        if not wishes:
            return {"rows": [], "empty": True, "club": club}

        # Get available coins for the character
        available = coin_summary(character).available

        wish_item_ids = [wish.item_id for wish in wishes]

        # One query for all shop stocks of wished items in open shops
        shop_stocks = list(
            ShopStock.objects.filter(
                shop__in=open_shops(club, today),
                item_id__in=wish_item_ids,
                item__retired=False,
            )
            .filter(models.Q(quantity__isnull=True) | models.Q(quantity__gt=0))
            .select_related("shop", "item")
        )
        # Compute price for each stock and sort by price, then street order
        for stock in shop_stocks:
            stock.computed_price = sell_price(stock)
        shop_stocks.sort(key=lambda s: (s.computed_price, s.shop.street_position, s.shop.name))

        # Build cheapest price per item
        # Cheapest price first, tie-breaker: shop street order
        cheapest = {}
        for stock in shop_stocks:
            item_id = stock.item_id
            if item_id not in cheapest:
                cheapest[item_id] = stock

        # Build rows
        rows = []
        for wish in wishes:
            item = wish.item
            stock = cheapest.get(item.pk)

            if stock:
                price_cp = sell_price(stock)
                shop = stock.shop
                price_source = "shop"
            else:
                # Fallback to base value
                price_cp = item.value_cp
                shop = None
                price_source = "base"

            # Calculate have_cp (capped at price_cp)
            have_cp = min(available, price_cp)
            max_cp = price_cp
            affordable = available >= price_cp

            # Build meter text
            if price_cp == 0:
                text = "No price yet"
                meter_amount = meter_unit = ""
            else:
                text = format_meter_text(have_cp, price_cp)
                meter_amount, meter_unit = meter_parts(have_cp, price_cp)

            # Build buy URL
            buy_url = None
            if stock and affordable and can_buy(character):
                reason = buy_block_reason(character)
                if not reason:
                    buy_url = reverse("shops:detail", args=[club.slug, stock.shop.pk])

            # Remove URL
            remove_url = reverse("wishlist:toggle", args=[club.slug, item.pk])

            rows.append(
                {
                    "item": item,
                    "shop": shop,
                    "price_cp": price_cp,
                    "have_cp": have_cp,
                    "max_cp": max_cp,
                    "affordable": affordable,
                    "text": text,
                    "meter_amount": meter_amount,
                    "meter_unit": meter_unit,
                    "buy_url": buy_url,
                    "remove_url": remove_url,
                    "price_source": price_source,
                }
            )

        return {"rows": rows, "empty": False, "club": club}

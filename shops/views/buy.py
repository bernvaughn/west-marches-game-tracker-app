from urllib.parse import urlsplit

from django.conf import settings
from django.contrib import messages
from django.http import Http404
from django.urls import reverse
from django.utils import timezone

from accounts.htmx import htmx_or_redirect, in_place_or_redirect, is_htmx, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.ratelimit import rate_limit
from accounts.scoping import club_get_object_or_404
from items.services import StackedPricingService
from ledger.coins import format_coins
from ledger.services import InsufficientFunds, available_coins
from player_characters.inventory import coin_summary
from player_characters.junk import junk_value
from player_characters.life import LifeError, buy_block_reason
from player_characters.selection import selected_character
from shops.buying import buy as buy_service
from shops.forms.buy import BuyForm
from shops.greetings import mark_sale
from shops.models import Shop, ShopStock
from shops.services import PriceChanged, ShopError, format_vs_base_text, is_open, sell_price
from shops.views.browse import _confirm_modal_context, _parse_quantity, add_recent_shop
from wishlist.services import clear_on_purchase


@club_member_required
@rate_limit(
    prefix="shop_buy",
    limit=lambda: settings.RATELIMIT_SHOP_BUY_ATTEMPTS,
    window=lambda: settings.RATELIMIT_SHOP_BUY_WINDOW,
    key_func=lambda req, **kwargs: str(req.user.id),
    count_methods=("POST",),
)
def buy(request, club_slug, shop_id, stock_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    stock = club_get_object_or_404(request, ShopStock, pk=stock_id, shop=shop)
    if not is_open(shop, timezone.localdate()) or stock.item.retired:
        raise Http404
    character = selected_character(request)
    unit_price = sell_price(stock)
    # For stacked items: value of one bundle at 100% for "vs base" comparison
    if stock.item.is_stacked:
        base_value = StackedPricingService.bundle_price(stock.item, stock.bundle_units, 100)
    else:
        base_value = stock.item.value_cp
    sell_percent = stock.sell_percent if stock.sell_percent is not None else stock.shop.sell_percent
    vs_base = unit_price - base_value
    error = None
    if stock.quantity == 0:
        error = "Already sold: someone bought the last one."

    if request.method == "POST":
        form = BuyForm(request.POST, max_quantity=stock.quantity)
        if character is not None and form.is_valid():
            quantity = form.cleaned_data["quantity"]
            expected_price = request.POST.get("expected_price")
            if expected_price is not None:
                try:
                    expected_price = int(expected_price)
                except (TypeError, ValueError):
                    expected_price = None
            try:
                entry = buy_service(
                    character,
                    stock,
                    quantity,
                    actor=request.user,
                    expected_price=expected_price,
                )
            except InsufficientFunds:
                error = (
                    f"{character} cannot afford this: needs "
                    f"{format_coins(unit_price * quantity)}, has "
                    f"{format_coins(available_coins(character))} available."
                )
            except PriceChanged as exc:
                # Price changed since the page was rendered: do not buy.
                # Re-read stock and re-render the modal at the new price with a
                # warning, so a second click confirms at the new price.
                error = str(exc)
                stock.refresh_from_db()
                unit_price = sell_price(stock)
                if stock.item.is_stacked:
                    base_value = StackedPricingService.bundle_price(
                        stock.item, stock.bundle_units, 100
                    )
                else:
                    base_value = stock.item.value_cp
                sell_percent = (
                    stock.sell_percent
                    if stock.sell_percent is not None
                    else stock.shop.sell_percent
                )
                vs_base = unit_price - base_value
            except ShopError as exc:
                error = str(exc)
            except LifeError as exc:
                error = str(exc)
            else:
                note = entry.note
                if clear_on_purchase(character, stock.item):
                    note = f"{note} Removed from {character.name}'s wishlist."
                add_recent_shop(request, shop.pk)
                mark_sale(request, shop, character)
                detail_url = reverse(
                    "shops:detail", kwargs={"club_slug": club_slug, "shop_id": shop.pk}
                )
                came_from = urlsplit(request.headers.get("HX-Current-URL", "")).path
                if is_htmx(request) and came_from == detail_url:
                    return in_place_or_redirect(
                        request, detail_url, message=note, events=("shopStockChanged",)
                    )
                messages.success(request, note)
                return htmx_or_redirect(request, detail_url)
    elif "quantity" in request.GET:
        form = BuyForm(request.GET, max_quantity=stock.quantity)
    else:
        form = BuyForm(max_quantity=stock.quantity)

    if error is None and request.method != "POST":
        reason = buy_block_reason(character)
        if reason:
            error = reason

    stock.refresh_from_db()
    quantity = _parse_quantity(form)
    units = quantity * stock.bundle_units
    total = unit_price * quantity
    context = _confirm_modal_context(
        character,
        shop,
        quantity,
        unit_price,
        total,
        form,
        error,
        stock=stock,
        base_value=base_value,
        sell_percent=sell_percent,
        vs_base_text=format_vs_base_text(vs_base),
        coins=coin_summary(character) if character else None,
        junk_value=junk_value(character) if character else 0,
        sold_out=stock.quantity == 0,
        units=units,
        bundle_units=stock.bundle_units,
    )
    context["shortfall"] = -context["after"] if context["short"] else 0
    return render_modal_or_page(request, "shops/buy/_confirm.html", "shops/buy/buy.html", context)

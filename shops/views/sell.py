from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.htmx import (
    htmx_or_redirect,
    hx_response,
    is_htmx,
    render_modal_or_page,
    set_hx_headers,
)
from accounts.permissions import club_member_required
from accounts.ratelimit import rate_limit
from accounts.scoping import club_get_object_or_404
from items.models import Item
from items.services import StackedPricingService
from ledger.coins import format_coins
from ledger.services import InsufficientItems, available_items, held_items
from play_sessions.core import club_today
from player_characters.junk import junk_rows, reduce_junk
from player_characters.life import (
    InventoryLocked,
    LifeError,
    inventory_lock_reason,
    inventory_lock_url,
    sell_block_reason,
)
from player_characters.lock_ui import flash_lock
from player_characters.selection import selected_character
from shops.buy_rules import buy_percent_for, shop_buys
from shops.forms.sell import SellForm
from shops.greetings import mark_sale
from shops.models import Shop
from shops.selling import sale_total
from shops.selling import sell as do_sell
from shops.services import ShopError, buy_price, is_open
from shops.views.browse import (
    _confirm_modal_context,
    _inventory_context,
    _parse_quantity,
    add_recent_shop,
)


@club_member_required
@rate_limit(
    prefix="shop_sell",
    limit=lambda: settings.RATELIMIT_SHOP_SELL_ATTEMPTS,
    window=lambda: settings.RATELIMIT_SHOP_SELL_WINDOW,
    key_func=lambda req, **kwargs: str(req.user.id),
    count_methods=("POST",),
)
def sell_item(request, club_slug, shop_id, item_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    if not is_open(shop, club_today(request.club)):
        raise Http404("Shop is closed.")
    item = club_get_object_or_404(request, Item, pk=item_id)
    club = request.club
    target = reverse("shops:detail", kwargs={"club_slug": club.slug, "shop_id": shop.pk})
    character = selected_character(request)

    # GET: open the inline sell confirm modal for the shop page (HTMX), or
    # redirect to the shop detail for a direct URL hit (existing behaviour).
    if request.method == "GET":
        if not is_htmx(request):
            return redirect(target)
        return render(
            request,
            "shops/browse/_sell_confirm_modal.html",
            _sell_modal_context(request, shop, character, item),
        )

    # POST: process the sale (existing behaviour).
    error = None
    try:
        quantity = int(request.POST.get("quantity", ""))
        if quantity < 1:
            raise ValueError
    except ValueError:
        quantity = 0
        error = "Enter a quantity of 1 or more."
    if error is None and character is None:
        error = "You have no character in this club."
    if error is None:
        sell_reason = sell_block_reason(character)
        if sell_reason:
            lock_reason = inventory_lock_reason(character)
            if lock_reason and sell_reason == lock_reason:
                flash_lock(
                    request,
                    InventoryLocked(sell_reason, inventory_lock_url(character)),
                )
                return htmx_or_redirect(request, target)
            error = sell_reason
        else:
            available = available_items(character).get(item.pk, 0)
            junk = {r.item.pk: r.quantity for r in junk_rows(character)}
            if not shop_buys(shop, item):
                error = f"{shop} does not buy {item}."
            elif quantity > available:
                error = f"Not enough {item} available to sell."
            elif quantity > junk.get(item.pk, 0) and request.POST.get("confirmed") != "1":
                total = sale_total(shop, item, quantity)
                if item.is_stacked and total == 0:
                    unit_text = StackedPricingService.unit_label(item, quantity)
                    error = f"{unit_text} is worth less than 1 cp here. Set it aside instead."
                else:
                    return render_modal_or_page(
                        request,
                        "shops/sell/_confirm_modal.html",
                        "shops/sell/confirm.html",
                        _confirm_modal_context(
                            character,
                            shop,
                            quantity,
                            buy_price(shop, item),
                            total,
                            form=None,
                            error=None,
                            selling=True,
                            item=item,
                            buy_percent=buy_percent_for(shop, item),
                            unit_text=StackedPricingService.unit_label(item, quantity),
                            junk_quantity=junk.get(item.pk, 0),
                            held=held_items(character).get(item.pk, 0),
                            available=available,
                        ),
                    )
            else:
                try:
                    with transaction.atomic():
                        entry = do_sell(character, shop, item, quantity, actor=request.user)
                        reduce_junk(character, {item: quantity})
                except InsufficientItems:
                    error = f"Not enough {item} available to sell."
                except ShopError as e:
                    error = str(e)
                except LifeError as exc:
                    if isinstance(exc, InventoryLocked):
                        flash_lock(request, exc)
                        return htmx_or_redirect(request, target)
                    error = str(exc)
                else:
                    total = sum(line.coins for line in entry.lines.all())
                    unit_text = StackedPricingService.unit_label(item, quantity)
                    toast_message = f"Sold {unit_text} to {shop} for {format_coins(total)}."
                    add_recent_shop(request, shop.pk)
                    mark_sale(request, shop, character)
                    if is_htmx(request):
                        # Do not queue a session message: an HTMX 204/fragment
                        # response never renders the flash slot, so the message
                        # would stay queued until the next full page load and
                        # appear stale. Show a toast via HX-Trigger instead.
                        hx_target = request.headers.get("HX-Target")
                        trigger = {
                            "shopStockChanged": True,
                            "appModalClose": True,
                            "toast": {"message": toast_message, "type": "success"},
                        }
                        if hx_target == "#your-inventory":
                            context = {
                                "shop": shop,
                                "is_open": is_open(shop, club_today(club)),
                                "club": club,
                            }
                            context.update(_inventory_context(character, shop))
                            response = render(
                                request,
                                "shops/browse/_your_inventory.html",
                                context,
                            )
                            return set_hx_headers(response, trigger=trigger)
                        # For modal submissions, return 204 with triggers to
                        # refresh inventory and close modal
                        return hx_response(trigger=trigger, status=204)
                    messages.success(request, toast_message)
    if error:
        if is_htmx(request) and character:
            context = _sell_modal_context(request, shop, character, item)
            if context["form"].errors:
                return render(request, "shops/browse/_sell_confirm_modal.html", context)
        messages.error(request, error)
    return htmx_or_redirect(request, target)


def _sell_modal_context(request, shop, character, item):
    """Preview the quantity or show validation errors after a failed sale."""
    error = None
    sell_reason = (
        sell_block_reason(character) if character else "You have no character in this club."
    )
    if sell_reason:
        error = sell_reason
    junk = {r.item.pk: r.quantity for r in junk_rows(character)} if character else {}
    available = available_items(character).get(item.pk, 0) if character else 0
    data = request.POST if request.method == "POST" else request.GET or None
    form = SellForm(data, max_quantity=available)
    quantity = _parse_quantity(form)
    price = buy_price(shop, item)
    total = 0
    unit_text = ""
    if not form.errors:
        total = sale_total(shop, item, quantity)
        unit_text = StackedPricingService.unit_label(item, quantity)
    if not shop_buys(shop, item):
        error = f"{shop} does not buy {item}."
    elif not form.errors and item.is_stacked and total == 0:
        error = f"{unit_text} is worth less than 1 cp here. Set it aside instead."
    return _confirm_modal_context(
        character,
        shop,
        quantity,
        price,
        total,
        form,
        error,
        selling=True,
        item=item,
        units=quantity,
        unit_text=unit_text,
        buy_percent=buy_percent_for(shop, item),
        junk_quantity=junk.get(item.pk, 0),
        available=available,
        held=held_items(character).get(item.pk, 0) if character else 0,
    )

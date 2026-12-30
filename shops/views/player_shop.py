from django.contrib import messages
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse

from accounts.htmx import htmx_or_redirect, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from core.numbers import int_or
from items.models import Item
from items.services import StackedPricingService
from ledger.coins import format_coins
from ledger.services import InsufficientFunds, LedgerError, available_coins
from player_characters.access import owns_character
from player_characters.inventory import coin_summary, inventory_rows
from player_characters.junk import junk_value
from player_characters.life import (
    InventoryLocked,
    LifeError,
    buy_block_reason,
    inventory_lock_reason,
)
from player_characters.lock_ui import flash_lock
from player_characters.models import Character
from player_characters.player_shop import (
    PlayerShopError,
    buy_from,
    has_listing,
    listed_rows,
    stall_block_reason,
    stall_price,
)
from player_characters.selection import selected_character
from shops.forms.buy import BuyForm


def _load_stall(request, character_id):
    seller = club_get_object_or_404(request, Character, pk=character_id)
    if seller.owner and seller.owner.deactivated_at is not None:
        raise Http404("No stall here.")
    if seller.is_dead or seller.is_archived:
        raise Http404("No stall here.")
    is_own = owns_character(request.user, seller)
    if not is_own and not has_listing(seller):
        raise Http404("No stall here.")
    return seller, is_own


@club_member_required
def player_shop(request, club_slug, character_id):
    seller, is_own = _load_stall(request, character_id)
    buyer = selected_character(request)
    rows = listed_rows(seller)
    inventory = inventory_rows(buyer) if buyer else []
    seller_lock_reason = None
    if is_own:
        seller_lock_reason = inventory_lock_reason(seller)
    return render(
        request,
        "shops/player/detail.html",
        {
            "seller": seller,
            "rows": rows,
            "is_own": is_own,
            "buyer": buyer,
            "inventory_rows": inventory,
            "inventory_coins": coin_summary(buyer) if buyer else None,
            "inventory_has_holds": any(r.held for r in inventory),
            "seller_lock_reason": seller_lock_reason,
        },
    )


@club_member_required
def buy(request, club_slug, character_id, item_id):
    seller, is_own = _load_stall(request, character_id)
    item = club_get_object_or_404(request, Item, pk=item_id)
    listed = next((r.quantity for r in listed_rows(seller) if r.item.pk == item.pk), 0)
    block = stall_block_reason(item)
    if not is_own and not listed and not block:
        raise Http404("Not listed.")
    buyer = selected_character(request)
    error = block or None
    if is_own or (buyer is not None and buyer.owner_id == seller.owner_id):
        error = "This is your stall."
    max_quantity = max(listed, 1)
    stall_url = reverse(
        "shops:player_shop", kwargs={"club_slug": club_slug, "character_id": seller.pk}
    )

    if request.method == "POST":
        form = BuyForm(request.POST, max_quantity=max_quantity)
        if error is None and buyer is not None and form.is_valid():
            quantity = form.cleaned_data["quantity"]
            try:
                entry = buy_from(buyer, seller, item, quantity, actor=request.user)
            except InsufficientFunds:
                error = (
                    f"{buyer} cannot afford this: needs "
                    f"{format_coins(stall_price(item, quantity))}, has "
                    f"{format_coins(available_coins(buyer))} available."
                )
            except PlayerShopError as exc:
                error = str(exc)
            except LedgerError:
                error = "This sale could not be recorded."
            except LifeError as exc:
                if isinstance(exc, InventoryLocked):
                    flash_lock(request, exc)
                    return htmx_or_redirect(request, stall_url)
                error = str(exc)
            else:
                messages.success(request, entry.note)
                target = (
                    stall_url
                    if has_listing(seller)
                    else reverse("shops:index", kwargs={"club_slug": club_slug})
                )
                return htmx_or_redirect(request, target)
    elif "quantity" in request.GET:
        form = BuyForm(request.GET, max_quantity=max_quantity)
    else:
        form = BuyForm(max_quantity=max_quantity)

    if error is None and request.method != "POST":
        reason = buy_block_reason(buyer)
        if reason:
            error = reason

    quantity = 1
    if form.is_bound and form.is_valid():
        quantity = form.cleaned_data["quantity"]
    elif form.is_bound:
        quantity = max(int_or(form.data.get("quantity", 1), 0), 0)
    price = stall_price(item, quantity) if quantity >= 1 else 0
    total = price
    before = available_coins(buyer) if buyer else None
    after = before - total if buyer else None
    return render_modal_or_page(
        request,
        "shops/player/_confirm.html",
        "shops/player/buy.html",
        {
            "seller": seller,
            "item": item,
            "listed": listed,
            "price": price,
            "quantity": quantity,
            "total": total,
            "unit_text": StackedPricingService.unit_label(item, quantity) if quantity >= 1 else "",
            "before": before,
            "after": after,
            "short": buyer is not None and after < 0,
            "shortfall": -after if buyer is not None and after < 0 else 0,
            "form": form,
            "error": error,
            "buyer": buyer,
            "coins": coin_summary(buyer) if buyer else None,
            "stall_url": stall_url,
            "can_buy": error is None and listed > 0,
            "max_quantity": max_quantity,
            "junk_value": junk_value(buyer) if buyer else 0,
        },
    )

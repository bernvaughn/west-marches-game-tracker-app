from django.conf import settings
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from accounts.htmx import htmx_or_redirect, hx_response, is_htmx
from accounts.permissions import club_member_required
from accounts.ratelimit import rate_limit
from accounts.scoping import club_get_object_or_404
from items.models import Item
from items.services import StackedPricingService
from ledger.coins import format_coins
from ledger.services import InsufficientItems
from player_characters.life import InventoryLocked, LifeError, buy_block_reason
from player_characters.lock_ui import flash_lock
from player_characters.selection import selected_character
from shops.disenchant import removable_rows
from shops.disenchant import remove_enchantment as do_remove
from shops.enchant_lines import offers_enchanting, removal_buy_percent, removal_credit
from shops.models import Shop
from shops.services import PriceChanged, ShopError, is_open
from shops.views.browse import add_recent_shop


def _parse_units(raw, available, stacked):
    """Clamp the requested units to 1..available. A plain item is always 1."""
    if not stacked:
        return 1
    try:
        units = int(raw)
    except (TypeError, ValueError):
        units = 1
    return max(1, min(units, max(available, 1)))


def _modal_context(character, shop, item, units, error=None):
    row = None
    if character is not None:
        row = next((r for r in removable_rows(character, shop) if r.item.pk == item.pk), None)
    available = row.available if row else 0
    units = _parse_units(units, available, item.is_stacked)
    if error is None:
        if character is None:
            error = "You have no character in this club."
        else:
            error = buy_block_reason(character)
    if not error and row is None:
        error = f"You have no {item.name} to remove the enchantment from."
    if not error and row.reason:
        error = row.reason
    credit = 0
    if item.enchantment_id is not None and item.base_item_id is not None:
        credit = removal_credit(shop, item, units)
    return {
        "character": character,
        "shop": shop,
        "item": item,
        "base": item.base_item,
        "units": units,
        "unit_text": StackedPricingService.unit_label(item, units),
        "available": available,
        "credit": credit,
        "buy_percent": (
            removal_buy_percent(shop, item.enchantment) if item.enchantment_id else shop.buy_percent
        ),
        "error": error,
    }


@club_member_required
@rate_limit(
    prefix="shop_disenchant",
    limit=lambda: settings.RATELIMIT_SHOP_SELL_ATTEMPTS,
    window=lambda: settings.RATELIMIT_SHOP_SELL_WINDOW,
    key_func=lambda req, **kwargs: str(req.user.id),
    count_methods=("POST",),
)
def remove_enchantment(request, club_slug, shop_id, item_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    if not is_open(shop, timezone.localdate()):
        raise Http404("Shop is closed.")
    if not offers_enchanting(shop):
        raise Http404("This shop does not remove enchantments.")
    item = club_get_object_or_404(request, Item, pk=item_id)
    target = reverse("shops:detail", kwargs={"club_slug": request.club.slug, "shop_id": shop.pk})
    character = selected_character(request)

    if request.method == "GET":
        if not is_htmx(request):
            return redirect(target)
        context = _modal_context(character, shop, item, request.GET.get("units"))
        return render(request, "shops/disenchant/_confirm_modal.html", context)

    if character is None:
        messages.error(request, "You have no character in this club.")
        return htmx_or_redirect(request, target)
    available = next(
        (r.available for r in removable_rows(character, shop) if r.item.pk == item.pk), 0
    )
    units = _parse_units(request.POST.get("units"), available, item.is_stacked)
    try:
        expected = int(request.POST.get("expected_credit", ""))
    except ValueError:
        expected = None
    try:
        do_remove(character, shop, item, units, actor=request.user, expected_credit=expected)
    except InventoryLocked as exc:
        flash_lock(request, exc)
        return htmx_or_redirect(request, target)
    except PriceChanged as exc:
        error = str(exc)
    except (ShopError, LifeError, InsufficientItems) as exc:
        error = str(exc)
    else:
        credit = removal_credit(shop, item, units)
        unit_text = StackedPricingService.unit_label(item, units)
        message = f"{unit_text} is now {item.base_item}. Credited {format_coins(credit)}."
        add_recent_shop(request, shop.pk)
        if is_htmx(request):
            return hx_response(
                trigger={
                    "shopStockChanged": True,
                    "appModalClose": True,
                    "toast": {"message": message, "type": "success"},
                },
                status=204,
            )
        messages.success(request, message)
        return redirect(target)
    if is_htmx(request):
        context = _modal_context(character, shop, item, units, error=str(error))
        return render(request, "shops/disenchant/_confirm_modal.html", context)
    messages.error(request, error)
    return redirect(target)

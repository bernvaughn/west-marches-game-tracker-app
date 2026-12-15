from django.conf import settings
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from accounts.htmx import hx_response, is_htmx, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.plan_limits import LimitReached
from accounts.ratelimit import rate_limit
from accounts.scoping import club_get_object_or_404
from items.enchanting import EnchantingError, generated_name
from items.limits import plan_notice
from items.services import StackedPricingService
from ledger.coins import format_coins
from ledger.services import InsufficientFunds, InsufficientItems, available_coins
from player_characters.life import LifeError, buy_block_reason
from player_characters.selection import selected_character
from shops.enchant import enchant as enchant_service
from shops.enchant import enchantable_rows
from shops.enchant_lines import enchant_price
from shops.models import Shop, ShopEnchantment
from shops.services import AlreadySold, PriceChanged, ShopError, is_open
from shops.views.browse import add_recent_shop


def _int(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@club_member_required
@rate_limit(
    prefix="shop_enchant",
    limit=lambda: settings.RATELIMIT_SHOP_BUY_ATTEMPTS,
    window=lambda: settings.RATELIMIT_SHOP_BUY_WINDOW,
    key_func=lambda req, **kwargs: str(req.user.id),
    count_methods=("POST",),
)
def enchant(request, club_slug, shop_id, line_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    line = club_get_object_or_404(request, ShopEnchantment, pk=line_id, shop=shop)
    if not is_open(shop, timezone.localdate()) or line.enchantment.retired:
        raise Http404
    enchantment = line.enchantment
    character = selected_character(request)
    rows = enchantable_rows(character, line)
    data = request.POST if request.method == "POST" else request.GET
    choices = enchantment.choices or []
    choice = (data.get("choice") or "").strip()
    row = next((r for r in rows if str(r.item.pk) == data.get("item", "")), None)
    units = _int(data.get(f"units_{row.item.pk}") or data.get("units"), 1) if row else 1
    expected_price = _int(data.get("expected_price"))
    error = None
    step = "pick"

    if data.get("item") and row is None:
        error = "Pick an item you can enchant."
    elif row is not None:
        if not row.item.is_stacked:
            units = 1
        if units < 1 or units > row.available:
            error = f"Enter a quantity from 1 to {row.available}."
            row = None
        elif choices and choice not in choices and request.method == "GET":
            error = f"Pick a {(enchantment.choice_label or 'choice').lower()}."
            row = None
        elif request.method == "POST" or not data.get("back"):
            step = "confirm"

    if request.method == "POST" and step == "confirm" and character is not None:
        try:
            entry = enchant_service(
                character,
                line,
                row.item,
                units=units,
                choice=choice,
                actor=request.user,
                expected_price=expected_price,
            )
        except InsufficientFunds:
            error = (
                f"{character} cannot afford this: needs "
                f"{format_coins(enchant_price(line, units))}, has "
                f"{format_coins(available_coins(character))} available."
            )
        except PriceChanged as exc:
            error = str(exc)
            line.refresh_from_db()
        except (ShopError, EnchantingError, LifeError, InsufficientItems) as exc:
            error = str(exc)
        except LimitReached as exc:
            error = plan_notice(exc)
        else:
            add_recent_shop(request, shop.pk)
            if is_htmx(request):
                return hx_response(
                    trigger={
                        "shopStockChanged": True,
                        "appModalClose": True,
                        "toast": {"message": entry.note, "type": "success"},
                    },
                    status=204,
                )
            messages.success(request, entry.note)
            return redirect(
                reverse("shops:detail", kwargs={"club_slug": club_slug, "shop_id": shop.pk})
            )
    elif request.method == "POST" and step == "pick":
        step = "pick"

    line.refresh_from_db()
    sold_out = line.quantity == 0
    reason = buy_block_reason(character)
    if request.method != "POST" and error is None:
        if sold_out:
            error = AlreadySold.default_message
        elif reason:
            error = reason
    price = enchant_price(line, units)
    before = available_coins(character) if character else 0
    context = {
        "shop": shop,
        "line": line,
        "enchantment": enchantment,
        "character": character,
        "rows": rows,
        "step": step,
        "row": row,
        "units": units,
        "choice": choice,
        "choices": choices,
        "price": price,
        "per_unit": enchant_price(line, 1),
        "result_name": generated_name(row.item, enchantment, choice) if row else "",
        "unit_text": StackedPricingService.unit_label(row.item, units) if row else "",
        "before": before,
        "after": before - price,
        "short": before - price < 0,
        "sold_out": sold_out,
        "block_reason": reason,
        "error": error,
    }
    return render_modal_or_page(
        request, "shops/enchant/_modal.html", "shops/enchant/page.html", context
    )

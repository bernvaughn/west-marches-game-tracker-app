from django.http import Http404
from django.urls import reverse

from accounts.htmx import htmx_or_redirect, in_place_or_redirect, is_htmx, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from play_sessions.core import club_today
from player_characters.junk import junk_rows
from player_characters.life import (
    InventoryLocked,
    inventory_lock_reason,
    inventory_lock_url,
    sell_block_reason,
)
from player_characters.lock_ui import flash_lock
from player_characters.selection import selected_character
from shops.greetings import mark_sale
from shops.models import Shop
from shops.services import is_open, open_shops
from shops.services.junk_selling import (
    build_junk_rows,
    junk_offers,
    parse_sell_form,
    rows_total,
    sell_junk_post,
    sold_message,
    split_refused,
)
from shops.views.browse import add_recent_shop

NONE_TICKED = "Tick at least one item."


@club_member_required
def pick_shop(request, club_slug):
    """Pick a shop for selling junk -- redirects to sell_junk for that shop."""
    character = selected_character(request)
    if character is None:
        raise Http404("No character selected.")
    today = club_today(request.club)
    open_shop_list = list(open_shops(request.club, today).order_by("street_position", "name"))
    if not open_shop_list:
        return render_modal_or_page(
            request,
            "shops/sell/_shop_picker_modal.html",
            "shops/sell/shop_pickers_page.html",
            {"character": character, "offers": [], "no_shops": True},
        )
    junk = junk_rows(character)
    offers = [
        {"shop": shop, "refused": ", ".join(item.name for item in refused)}
        for shop, refused in junk_offers(open_shop_list, [r.item for r in junk])
    ]
    if not junk:
        offers = [{"shop": shop, "refused": ""} for shop in open_shop_list]
    if junk and not offers:
        return render_modal_or_page(
            request,
            "shops/sell/_shop_picker_modal.html",
            "shops/sell/shop_pickers_page.html",
            {"character": character, "offers": [], "no_shops": False, "no_buyer": True},
        )
    if len(offers) == 1:
        shop = offers[0]["shop"]
        if is_htmx(request):
            return _render_junk(request, club_slug, shop, character)
        shop_url = reverse("shops:sell_junk", args=[club_slug, shop.pk])
        return htmx_or_redirect(request, shop_url)
    return render_modal_or_page(
        request,
        "shops/sell/_shop_picker_modal.html",
        "shops/sell/shop_pickers_page.html",
        {
            "character": character,
            "offers": offers,
            "refusing": len(open_shop_list) - len(offers),
            "no_shops": False,
            "no_buyer": False,
        },
    )


@club_member_required
def sell_junk(request, club_slug, shop_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    if not is_open(shop, club_today(request.club)):
        raise Http404("Shop is closed.")
    character = selected_character(request)
    error, posted = None, None
    if request.method == "POST" and character is not None:
        error, posted, entries = sell_junk_post(request, character, shop, request.POST, flash=False)
        if error is None and entries is not None:
            add_recent_shop(request, shop.pk)
            mark_sale(request, shop, character)
            shop_url = reverse("shops:detail", args=[club_slug, shop.pk])
            return in_place_or_redirect(
                request,
                shop_url,
                message=sold_message(shop, entries),
                events=("shopStockChanged", "junkChanged", "sheetInventoryChanged"),
            )
        if error:
            lock_reason = inventory_lock_reason(character)
            if lock_reason and error == lock_reason:
                flash_lock(
                    request,
                    InventoryLocked(error, inventory_lock_url(character)),
                )
                shop_url = reverse("shops:detail", args=[club_slug, shop.pk])
                return htmx_or_redirect(request, shop_url)
    elif request.GET.get("recalc") and character is not None:
        # htmx asks again as ticks and quantities change, so the total follows them.
        _, _, posted = parse_sell_form(request.GET, character, shop)
    return _render_junk(request, club_slug, shop, character, error=error, posted=posted)


def _render_junk(request, club_slug, shop, character, *, error=None, posted=None):
    locked = False
    if error is None and request.method != "POST":
        reason = sell_block_reason(character)
        if reason:
            lock_reason = inventory_lock_reason(character)
            if lock_reason and reason == lock_reason:
                error = reason
                locked = True
            else:
                error = reason
    rows = build_junk_rows(character, shop, posted) if character is not None else []
    rows, refused = split_refused(rows)
    form_url = reverse("shops:sell_junk", args=[club_slug, shop.pk])
    return render_modal_or_page(
        request,
        "shops/sell/_junk_modal.html",
        "shops/sell/junk.html",
        {
            "shop": shop,
            "character": character,
            "rows": rows,
            "left_out": len(refused),
            "error": error,
            "locked": locked,
            "total": rows_total(rows),
            "form_url": form_url,
        },
    )

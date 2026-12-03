from django.contrib import messages
from django.http import Http404
from django.urls import reverse
from django.utils import timezone

from accounts.htmx import htmx_or_redirect, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from ledger.coins import format_coins
from player_characters.life import LifeError, sell_block_reason
from player_characters.selection import selected_character
from shops.models import Shop
from shops.services import ShopError, is_open, open_shops
from shops.services.junk_selling import build_junk_rows, execute_sell_junk, parse_sell_form
from shops.views.browse import add_recent_shop

NONE_TICKED = "Tick at least one item."


@club_member_required
def pick_shop(request, club_slug):
    """Pick a shop for selling junk -- redirects to sell_junk for that shop."""
    character = selected_character(request)
    if character is None:
        raise Http404("No character selected.")
    today = timezone.localdate()
    open_shop_list = list(open_shops(request.club, today).order_by("street_position", "name"))
    if not open_shop_list:
        return render_modal_or_page(
            request,
            "shops/sell/_shop_picker_modal.html",
            "shops/sell/shop_pickers_page.html",
            {"character": character, "open_shops": [], "no_shops": True},
        )
    if len(open_shop_list) == 1:
        shop = open_shop_list[0]
        shop_url = reverse("shops:sell_junk", args=[club_slug, shop.pk])
        return htmx_or_redirect(request, shop_url)
    return render_modal_or_page(
        request,
        "shops/sell/_shop_picker_modal.html",
        "shops/sell/shop_pickers_page.html",
        {"character": character, "open_shops": open_shop_list, "no_shops": False},
    )


@club_member_required
def sell_junk(request, club_slug, shop_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    if not is_open(shop, timezone.localdate()):
        raise Http404("Shop is closed.")
    character = selected_character(request)
    error, posted = None, None
    if request.method == "POST" and character is not None:
        lines, error, posted = parse_sell_form(request.POST, character, shop)
        if error is None:
            try:
                entries = execute_sell_junk(character, shop, lines, actor=request.user)
            except ShopError as exc:
                error = str(exc)
            except LifeError as exc:
                error = str(exc)
            else:
                total = sum(
                    line.coins for entry in entries for line in entry.lines.all() if line.coins
                )
                messages.success(request, f"Sold junk to {shop} for {format_coins(total)}.")
                add_recent_shop(request, shop.pk)
                shop_url = reverse("shops:detail", args=[club_slug, shop.pk])
                # A full reload shows the "Sold junk" message with the total.
                return htmx_or_redirect(request, shop_url, trigger="junkChanged")
    elif request.GET.get("recalc") and character is not None:
        # htmx asks again as ticks and quantities change, so the total follows them.
        _, _, posted = parse_sell_form(request.GET, character, shop)
    if error is None and request.method != "POST":
        reason = sell_block_reason(character)
        if reason:
            error = reason
    rows = build_junk_rows(character, shop, posted) if character is not None else []
    return render_modal_or_page(
        request,
        "shops/sell/_junk_modal.html",
        "shops/sell/junk.html",
        {
            "shop": shop,
            "character": character,
            "rows": rows,
            "error": error,
            "total": sum(
                r["line_total"] for r in rows if r["ticked"] and 1 <= r["quantity"] <= r["junk"]
            ),
        },
    )

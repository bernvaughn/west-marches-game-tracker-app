"""Quick action views for dashboard: Sell junk and Buy potions modals."""

from django.contrib import messages
from django.http import Http404
from django.urls import reverse
from django.utils import timezone

from accounts.features import feature_required
from accounts.htmx import htmx_or_redirect, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters.junk import junk_rows
from player_characters.selection import selected_character
from shops.buying import buy as buy_service
from shops.forms.buy import BuyForm
from shops.models import ShopStock
from shops.services import get_healing_potion_stock, is_open, open_shops, sell_price
from shops.services.junk_selling import (
    build_junk_rows,
    junk_offers,
    parse_sell_form,
    rows_total,
    sell_junk_post,
    split_refused,
)


@club_member_required
@feature_required("shops")
def quick_action_sell_junk(request, club_slug):
    """Modal partial for selling all junk to the best available shop."""
    club = request.club
    character = selected_character(request)
    if character is None:
        raise Http404("No character selected.")

    # Find the best open shop for selling junk (highest buy percent, first by street order)
    today = timezone.localdate()
    open_shop_qs = open_shops(club, today).order_by(
        "-buy_percent", "street_position", "name", "keeper_name", "id"
    )
    shop, no_buyer = None, False
    items = [r.item for r in junk_rows(character)]
    if items:
        shop = next((s for s, _ in junk_offers(open_shop_qs, items)), None)
        no_buyer = shop is None
    if shop is None:
        shop = open_shop_qs.first()
    if shop is None:
        raise Http404("No open shops available.")

    if not is_open(shop, today):
        raise Http404("Shop is closed.")

    error, posted = None, None
    if request.method == "POST":
        error, posted, entries = sell_junk_post(request, character, shop, request.POST)
        if error is None and entries is not None:
            dashboard_url = reverse("accounts:player_dashboard", args=[club_slug])
            return htmx_or_redirect(request, dashboard_url, trigger="junkChanged")
    elif request.GET.get("recalc"):
        _, _, posted = parse_sell_form(request.GET, character, shop)

    rows = build_junk_rows(character, shop, posted)
    rows, refused = split_refused(rows)
    form_url = reverse("accounts:quick_action_sell_junk", args=[club_slug])
    return render_modal_or_page(
        request,
        "accounts/modals/_sell_junk.html",
        "accounts/modals/sell_junk.html",
        {
            "shop": shop,
            "character": character,
            "rows": rows,
            "left_out": len(refused),
            "no_buyer": no_buyer,
            "error": error,
            "total": rows_total(rows),
            "form_url": form_url,
        },
    )


@club_member_required
@feature_required("shops")
def quick_action_buy_potions(request, club_slug):
    """Modal partial for buying healing potions from open shops."""
    club = request.club
    character = selected_character(request)
    if character is None:
        raise Http404("No character selected.")

    today = timezone.localdate()

    # Get all healing potions from open shops with stock > 0
    stock_qs = get_healing_potion_stock(club, today)

    error = None
    selected_stock_id = None
    stock_data = []

    for stock in stock_qs:
        if not is_open(stock.shop, today) or stock.item.retired:
            continue
        price = sell_price(stock)
        available = stock.quantity if stock.quantity is not None else 999
        if available <= 0:
            continue
        stock_data.append(
            {
                "stock": stock,
                "price": price,
                "available": available,
            }
        )
        if selected_stock_id is None:
            selected_stock_id = stock.pk

    if not stock_data:
        # No potions available - this shouldn't happen if should_show works, but handle it
        return render_modal_or_page(
            request,
            "accounts/modals/_buy_potions.html",
            "accounts/modals/buy_potions.html",
            {"character": character, "stock_data": [], "error": "No healing potions available."},
        )

    selected_stock = None
    form = None
    quantity = 1
    total = 0
    before = None
    after = None
    short = False

    if request.method == "POST":
        selected_stock_id = request.POST.get("stock_id")
        if selected_stock_id:
            shop_pks = stock_qs.values_list("shop", flat=True)
            selected_stock = club_get_object_or_404(
                request, ShopStock, pk=selected_stock_id, shop__in=shop_pks
            )
            price = sell_price(selected_stock)
            available = selected_stock.quantity if selected_stock.quantity is not None else 999
            form = BuyForm(request.POST, max_quantity=available)
            if form.is_valid():
                quantity = form.cleaned_data["quantity"]
                try:
                    entry = buy_service(character, selected_stock, quantity, actor=request.user)
                except Exception as exc:
                    error = str(exc)
                else:
                    messages.success(request, entry.note)
                    dashboard_url = reverse("accounts:player_dashboard", args=[club_slug])
                    return htmx_or_redirect(request, dashboard_url)
    else:
        # GET - check for stock_id in query params or use first
        selected_stock_id = request.GET.get("stock_id", selected_stock_id)
        if selected_stock_id:
            shop_pks = stock_qs.values_list("shop", flat=True)
            selected_stock = club_get_object_or_404(
                request, ShopStock, pk=selected_stock_id, shop__in=shop_pks
            )
        else:
            selected_stock = stock_data[0]["stock"]
        price = sell_price(selected_stock)
        available = selected_stock.quantity if selected_stock.quantity is not None else 999
        form = BuyForm(max_quantity=available)

    # Calculate totals for display
    from ledger.services import available_coins

    before = available_coins(character)
    price = sell_price(selected_stock)
    total = price * quantity
    after = before - total
    short = after < 0

    # Refresh stock data with selected flag
    for sd in stock_data:
        sd["selected"] = sd["stock"].pk == selected_stock.pk
        sd["price"] = sell_price(sd["stock"])
        sd["available"] = sd["stock"].quantity if sd["stock"].quantity is not None else 999

    return render_modal_or_page(
        request,
        "accounts/modals/_buy_potions.html",
        "accounts/modals/buy_potions.html",
        {
            "character": character,
            "stock_data": stock_data,
            "selected_stock": selected_stock,
            "price": price,
            "form": form,
            "error": error,
            "quantity": quantity,
            "total": total,
            "before": before,
            "after": after,
            "short": short,
            "selected_stock_id": selected_stock_id,
        },
    )

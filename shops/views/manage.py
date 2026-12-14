from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import club_admin_required
from accounts.scoping import club_get_object_or_404, club_queryset
from items.services import StackedPricingService
from shops.forms.manage import (
    FixtureBuildingForm,
    ShopForm,
    StockAddForm,
    StockEditForm,
    StreetSettingsForm,
)
from shops.models import Shop, ShopStock, TownFixture
from shops.services import (
    open_shops,
    ordered_shops,
    percent_price,
    sell_price,
    set_street_layout,
)
from shops.street_kinds import street_kind_enabled
from shops.town import town_places
from shops.views.browse import STREET_ROW, effective_gaps, street_lots, street_stalls

PLACE_KINDS = ("shop", "quest", "downtime", "cartographer", "graveyard")


def _back(club_slug, shop):
    return redirect("shops:manage_edit", club_slug=club_slug, shop_id=shop.pk)


def _list_context(request, street_form):
    shops = ordered_shops(club_queryset(request, Shop)).annotate(stock_count=Count("stock"))
    open_ids = set(open_shops(request.club, timezone.localdate()).values_list("pk", flat=True))
    rows = [(shop, shop.pk in open_ids) for shop in shops]


def shop_edit(request, club_slug, shop_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    form = ShopForm(request.POST or None, instance=shop, club=request.club)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            form.save_departments(shop)
        messages.success(request, "Shop saved.")
        return _back(club_slug, shop)
    enchantment_rows = line_rows(shop)
    rows = []
    for stock in shop.stock.select_related("item__base_item", "item__enchantment").order_by(
        "item__name", "bundle_units"
    ):
        buy = stock.buy_percent if stock.buy_percent is not None else shop.buy_percent
        if stock.item.is_stacked:
            buy_price = StackedPricingService.sale_price(stock.item, stock.bundle_units, buy)
        else:
            buy_price = percent_price(stock.item.value_cp, buy)
        rows.append(
            {
                "stock": stock,
                "sell_price": sell_price(stock),
                "buy_price": buy_price,
            }
        )
    return render(
        request,
        "shops/manage/shop_form.html",
        {"form": form, "shop": shop, "rows": rows, "enchantment_rows": enchantment_rows},
    )
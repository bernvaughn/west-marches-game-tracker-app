from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import club_admin_required
from accounts.scoping import club_get_object_or_404, club_queryset
from items.services import StackedPricingService
from shops.forms.manage import ShopForm, StockAddForm, StockEditForm, StreetSettingsForm
from shops.models import Shop, ShopStock
from shops.services import (
    open_shops,
    ordered_shops,
    percent_price,
    sell_price,
    set_street_layout,
)
from shops.street_kinds import street_kind_enabled
from shops.views.browse import STREET_ROW, effective_gaps, street_lots, street_stalls


def _back(club_slug, shop):
    return redirect("shops:manage_edit", club_slug=club_slug, shop_id=shop.pk)


def _list_context(request, street_form):
    shops = ordered_shops(club_queryset(request, Shop)).annotate(stock_count=Count("stock"))
    open_ids = set(open_shops(request.club, timezone.localdate()).values_list("pk", flat=True))
    rows = [(shop, shop.pk in open_ids) for shop in shops]
    return {"rows": rows, "street_form": street_form}


@club_admin_required
def shop_list(request, club_slug):
    context = _list_context(request, StreetSettingsForm(instance=request.club))
    return render(request, "shops/manage/list.html", context)


@club_admin_required
@require_POST
def street_settings(request, club_slug):
    form = StreetSettingsForm(request.POST, instance=request.club)
    if form.is_valid():
        form.save()
        messages.success(request, "Street settings saved.")
        return redirect("shops:manage_list", club_slug=club_slug)
    return render(request, "shops/manage/list.html", _list_context(request, form))


@club_admin_required
def street_editor(request, club_slug):
    """Drag-and-drop grid to set the club's shop street order visually.
    Admin can add/remove blank lots before each club shop.
    """
    club = request.club
    min_gap = club.street_min_gap
    max_gap = club.street_max_gap
    stall_gap = club.street_stall_gap

    # Determine if gap controls are disabled (max_gap=0 or min==max).
    # Save button is always enabled so admins can still reorder when max_gap=0.
    gap_controls_disabled = max_gap == 0
    if gap_controls_disabled:
        gap_controls_disabled_reason = "Maximum gap is 0, so no blank lots are allowed."
    elif min_gap == max_gap:
        gap_controls_disabled = True
        gap_controls_disabled_reason = f"Gap is fixed at {min_gap} blank lot(s)."
    else:
        gap_controls_disabled_reason = ""

    if request.method == "POST":
        # Parse ordered shop IDs
        raw = request.POST.getlist("shop_order")
        ordered = []
        for value in raw:
            ordered.extend([part.strip() for part in value.split(",") if part.strip()])

        # Build gaps list aligned with valid, de-duplicated shop ids
        gap_map = {}
        for shop_id in ordered:
            gap_val = request.POST.get(f"gap_{shop_id}")
            if gap_val is not None:
                try:
                    gap_map[shop_id] = int(gap_val)
                except (TypeError, ValueError):
                    gap_map[shop_id] = None
            else:
                gap_map[shop_id] = None

        # Build ordered list of valid, de-duplicated shop ids and their gaps
        club_shop_ids = {str(s.pk) for s in club.shops.all()}
        valid_ordered = []
        valid_gaps = []
        seen = set()
        for shop_id in ordered:
            if shop_id not in club_shop_ids or shop_id in seen:
                continue
            seen.add(shop_id)
            valid_ordered.append(shop_id)
            valid_gaps.append(gap_map.get(shop_id))

        # set_street_layout handles no-op internally (skips write if layout unchanged)
        set_street_layout(club, valid_ordered, valid_gaps, min_gap=min_gap, max_gap=max_gap)
        messages.success(request, "Street layout saved.")

        return redirect("shops:street_editor", club_slug=club_slug)

    shops = ordered_shops(club_queryset(request, Shop))

    # Belt and braces: if the shop building kind is off, show no shops.
    # The URL middleware already 404s the shops namespace when shops are
    # off, but this also covers direct calls.
    if not street_kind_enabled(club, "shop"):
        shops = shops.none()

    stalls = street_stalls(club)

    # Build gap_rows for template: (shop, gap, is_open, min_gap_for_slot)
    today = timezone.localdate()
    open_shop_ids = set(open_shops(club, today).values_list("pk", flat=True))
    gaps = effective_gaps(shops, min_gap=min_gap, max_gap=max_gap)
    gap_rows = []
    is_open_by_shop_id = {}
    for idx, (shop, gap) in enumerate(zip(shops, gaps, strict=False)):
        slot_min_gap = 0 if idx == 0 else min_gap
        gap_rows.append(
            {
                "shop": shop,
                "gap": gap,
                "is_open": shop.pk in open_shop_ids,
                "slot_min_gap": slot_min_gap,
            }
        )
        is_open_by_shop_id[str(shop.pk)] = shop.pk in open_shop_ids

    lots = street_lots(
        shops,
        stalls,
        min_gap=min_gap,
        max_gap=max_gap,
        stall_gap=stall_gap,
        per_row=STREET_ROW,
    )
    # Annotate each shop lot with its open flag so the template can mark closed shops.
    for lot in lots:
        if lot.get("shop"):
            lot["is_open"] = is_open_by_shop_id.get(str(lot["shop"].pk), True)

    return render(
        request,
        "shops/manage/street_editor.html",
        {
            "lots": lots,
            "shops": shops,
            "stalls": stalls,
            "gap_rows": gap_rows,
            "min_gap": min_gap,
            "max_gap": max_gap,
            "stall_gap": stall_gap,
            "per_row": STREET_ROW,
            "gap_controls_disabled": gap_controls_disabled,
            "gap_controls_disabled_reason": gap_controls_disabled_reason,
            "is_open_by_shop_id": is_open_by_shop_id,
            "building_keys": [v for v, _ in Shop.Building.choices],
        },
    )


@club_admin_required
def shop_create(request, club_slug):
    form = ShopForm(request.POST or None, club=request.club)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            shop = form.save(commit=False)
            shop.club = request.club
            shop.save()
            form.save_departments(shop)
        messages.success(request, "Shop created.")
        return _back(club_slug, shop)
    return render(request, "shops/manage/shop_form.html", {"form": form})


@club_admin_required
def shop_edit(request, club_slug, shop_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    form = ShopForm(request.POST or None, instance=shop, club=request.club)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            form.save_departments(shop)
        messages.success(request, "Shop saved.")
        return _back(club_slug, shop)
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
        request, "shops/manage/shop_form.html", {"form": form, "shop": shop, "rows": rows}
    )


@club_admin_required
def stock_add(request, club_slug, shop_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    form = StockAddForm(request.POST or None, shop=shop)
    if request.method != "POST":
        preselect = request.GET.get("item", "")
        if preselect.isdigit() and form.fields["item"].queryset.filter(pk=int(preselect)).exists():
            form.initial["item"] = int(preselect)
    if request.method == "POST" and form.is_valid():
        stock = form.save(commit=False)
        stock.shop = shop
        stock.save()
        messages.success(request, "Item added.")
        return _back(club_slug, shop)
    return render(request, "shops/manage/stock_form.html", {"shop": shop, "form": form})


@club_admin_required
def stock_edit(request, club_slug, shop_id, stock_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    stock = club_get_object_or_404(request, ShopStock, pk=stock_id, shop=shop)
    form = StockEditForm(request.POST or None, instance=stock)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Stock saved.")
        return _back(club_slug, shop)
    return render(
        request, "shops/manage/stock_form.html", {"shop": shop, "stock": stock, "form": form}
    )


@club_admin_required
@require_POST
def stock_remove(request, club_slug, shop_id, stock_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    stock = club_get_object_or_404(request, ShopStock, pk=stock_id, shop=shop)
    stock.delete()
    messages.success(request, "Item removed.")
    return _back(club_slug, shop)

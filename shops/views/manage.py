from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from django.db.models.functions import Lower
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from accounts.permissions import club_admin_required
from accounts.plan_limits import LimitReached, can_add, require_room
from accounts.scoping import club_get_object_or_404, club_queryset
from core.numbers import int_or
from items.models import Item
from items.services import StackedPricingService
from play_sessions.core import club_today
from shops.add_to_shop import club_shops, takers
from shops.buy_rules import buy_terms
from shops.first_steps import mark_shop_checked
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
from shops.town import slot_gap, town_places
from shops.views.browse import STREET_ROW, street_lots, street_stalls
from shops.views.manage_enchantments import line_rows

PLACE_KINDS = ("shop", "quest", "downtime", "goal", "cartographer", "graveyard")


def _back(club_slug, shop, section="stock"):
    return redirect(reverse("shops:manage_edit", args=[club_slug, shop.pk], fragment=section))


def _list_context(request, street_form):
    shops = ordered_shops(club_queryset(request, Shop)).annotate(stock_count=Count("stock"))
    open_ids = set(open_shops(request.club, club_today(request.club)).values_list("pk", flat=True))
    rows = [(shop, shop.pk in open_ids) for shop in shops]
    return {"rows": rows, "street_form": street_form}


@club_admin_required
def shop_list(request, club_slug):
    mark_shop_checked(request)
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
    """Drag-and-drop grid to set the club's place street order visually.

    Lists shops, quests, downtime actions, club goals, cartographer and graveyard in one
    list. Admin can add/remove blank lots before each place.
    """
    club = request.club
    min_gap = club.street_min_gap
    max_gap = club.street_max_gap
    stall_gap = club.street_stall_gap

    # Determine if gap controls are disabled (max_gap=0 or min==max).
    gap_controls_disabled = max_gap == 0
    if gap_controls_disabled:
        gap_controls_disabled_reason = "Maximum gap is 0, so no blank lots are allowed."
    elif min_gap == max_gap:
        gap_controls_disabled = True
        gap_controls_disabled_reason = f"Gap is fixed at {min_gap} blank lot(s)."
    else:
        gap_controls_disabled_reason = ""

    today = club_today(club)

    if request.method == "POST":
        # Parse ordered place keys (shop:12, quest:3, downtime:5, goal:2, cartographer, graveyard)
        # Backward compatibility: shop_order uses bare shop IDs
        raw = request.POST.getlist("place_order")
        if not raw:
            raw = request.POST.getlist("shop_order")
        ordered = []
        for value in raw:
            ordered.extend([part.strip() for part in value.split(",") if part.strip()])

        # Build gaps map keyed by place key
        gap_map = {}
        for place_key in ordered:
            gap_map[place_key] = int_or(request.POST.get(f"gap_{place_key}"))

        # Build ordered list of valid, de-duplicated place keys and their gaps
        valid_ordered = []
        valid_gaps = []
        seen = set()
        for place_key in ordered:
            if place_key in seen:
                continue
            seen.add(place_key)
            valid_ordered.append(place_key)
            valid_gaps.append(gap_map.get(place_key))

        # set_street_layout handles no-op internally (skips write if layout unchanged)
        set_street_layout(club, valid_ordered, valid_gaps, min_gap=min_gap, max_gap=max_gap)

        # Save fixture building changes
        for kind in ("cartographer", "graveyard"):
            building = request.POST.get(f"{kind}-building")
            if building:
                fixture, _created = TownFixture.objects.get_or_create(
                    club=club,
                    kind=kind,
                    defaults={
                        "building": building,
                        "street_position": 0,
                    },
                )
                if fixture.building != building:
                    fixture.building = building
                    fixture.save(update_fields=["building"])

        messages.success(request, "Street layout saved.")
        return redirect("shops:street_editor", club_slug=club_slug)

    # GET: build gap rows for all place types
    places = town_places(club, today)

    # Belt and braces: if the shop building kind is off, show no shops.
    if not street_kind_enabled(club, "shop"):
        places = [p for p in places if p.kind != "shop"]

    stalls = street_stalls(club)

    # Build gap_rows for template: one row per place (all kinds)
    shop_places = [p.obj for p in places if p.kind == "shop"]
    prev_position = -1
    gap_rows = []
    fixture_forms = {}

    for row_index, place in enumerate(places):
        position = place.position if place.position is not None else prev_position + 1
        gap = slot_gap(position, prev_position, min_gap=min_gap, max_gap=max_gap)
        slot_min_gap = 0 if row_index == 0 else min_gap
        prev_position = position

        gap_rows.append(
            {
                "place_key": f"{place.kind}:{place.id}" if place.id is not None else place.kind,
                "place_id": place.id,
                "place_kind": place.kind,
                "place_name": place.name,
                "place_visible": place.visible,
                "place_hidden_reason": place.hidden_reason,
                "gap": gap,
                "slot_min_gap": slot_min_gap,
            }
        )

    # Fixture building forms for cartographer and graveyard
    fixtures = {f.kind: f for f in TownFixture.objects.for_club(club)}
    for kind in ("cartographer", "graveyard"):
        fixture = fixtures.get(kind)
        fixture_forms[kind] = FixtureBuildingForm(fixture=fixture) if fixture else None

    lots = street_lots(
        shop_places,
        stalls,
        min_gap=min_gap,
        max_gap=max_gap,
        stall_gap=stall_gap,
        per_row=STREET_ROW,
    )

    open_shop_ids = set(open_shops(club, today).values_list("pk", flat=True))
    is_open_by_shop_id = {str(pk): pk in open_shop_ids for pk in open_shop_ids}

    # Annotate each shop lot with its open flag so the template can mark closed shops.
    for lot in lots:
        if lot.get("shop"):
            lot["is_open"] = is_open_by_shop_id.get(str(lot["shop"].pk), True)

    return render(
        request,
        "shops/manage/street_editor.html",
        {
            "lots": lots,
            "places": places,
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
            "fixture_forms": fixture_forms,
        },
    )


@club_admin_required
def shop_create(request, club_slug):
    form = ShopForm(request.POST or None, club=request.club)
    limit_message = None
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                require_room(request.club, "town")
                shop = form.save(commit=False)
                shop.club = request.club
                shop.save()
                form.save_departments(shop)
        except LimitReached as exc:
            limit_message = exc.message
        else:
            messages.success(request, "Shop created.")
            return _back(club_slug, shop)
    elif request.method != "POST" and not (check := can_add(request.club, "town")).ok:
        limit_message = check.message
    return render(
        request, "shops/manage/shop_form.html", {"form": form, "limit_message": limit_message}
    )


SHOP_SECTION_TABS = [
    {"label": label, "url": f"#{anchor}", "active": False, "count": None}
    for label, anchor in [
        ("Stock", "stock"),
        ("Buy list", "buy-list"),
        ("Enchantments", "enchantments"),
        ("Shopkeeper lines", "shopkeeper-lines"),
        ("Details", "shop-details"),
        ("Look", "shop-look"),
    ]
]


@club_admin_required
def shop_edit(request, club_slug, shop_id):
    mark_shop_checked(request)
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    form = ShopForm(request.POST or None, instance=shop, club=request.club)
    if request.method == "POST" and form.is_valid():
        form.instance.is_starter = False
        with transaction.atomic():
            form.save()
            form.save_departments(shop)
        messages.success(request, "Shop saved.")
        section = "shop-look" if request.POST.get("section") == "look" else "shop-details"
        return _back(club_slug, shop, section)
    stocks = list(
        shop.stock.select_related("item__base_item", "item__enchantment").order_by(
            "item__name", "bundle_units"
        )
    )
    terms = buy_terms(shop, [stock.item for stock in stocks])
    rows = []
    for stock in stocks:
        buy = terms[stock.item_id]
        if buy is None:
            buy_price = None
        elif stock.item.is_stacked:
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
    buy_entries = shop.buy_entries.select_related("item__base_item", "item__enchantment").order_by(
        Lower("item__name"), "pk"
    )
    buy_tag_entries = shop.buy_tag_entries.select_related("tag").order_by(Lower("tag__name"), "pk")
    in_use = shop.buy_mode == Shop.BuyMode.WHITELIST
    return render(
        request,
        "shops/manage/shop_form.html",
        {
            "form": form,
            "shop": shop,
            "rows": rows,
            "enchantment_rows": line_rows(shop),
            "buy_entries": buy_entries,
            "buy_list_in_use": in_use,
            "buy_tag_entries": buy_tag_entries,
            "buy_list_empty": not buy_entries and not buy_tag_entries,
            "section_tabs": SHOP_SECTION_TABS,
        },
    )


@club_admin_required
@require_GET
def stock_add_pick(request, club_slug):
    """Send the admin to the "Add item" page of the shop that takes ``?item=``."""
    raw = request.GET.get("item", "")
    if not raw.isdigit():
        raise Http404
    item = club_get_object_or_404(request, Item, pk=int(raw), retired=False)
    if not club_shops(request.club).exists():
        return redirect("shops:manage_create", club_slug=club_slug)
    open_shops = list(takers(request.club, item))
    if len(open_shops) == 1:
        url = reverse("shops:stock_add", args=[club_slug, open_shops[0].pk])
        return redirect(f"{url}?item={item.pk}")
    taker_ids = {shop.pk for shop in open_shops}
    rows = [(shop, shop.pk in taker_ids) for shop in club_shops(request.club)]
    return render(request, "shops/manage/stock_pick.html", {"item": item, "rows": rows})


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
        stock = form.save()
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

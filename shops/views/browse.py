from urllib.parse import urlencode

from django.contrib.contenttypes.models import ContentType
from django.db.models import prefetch_related_objects
from django.db.models.functions import Lower
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View

from accounts.features import feature_enabled
from accounts.htmx import is_htmx, render_modal_or_page, set_hx_headers
from accounts.mixins import (
    CharacterContextMixin,
    ClubContextMixin,
    ClubScopedMixin,
    PermissionMixin,
)
from accounts.permissions import club_member_required
from core.whats_new import badge, opened_on, shop_windows, since_day
from items.containers import containers_with_preview
from items.enchanting import BASE_PLACEHOLDER, stacked_kinds
from ledger.services import available_coins
from player_characters.life import buy_block_reason, can_buy, sell_block_reason
from player_characters.models import Character
from player_characters.player_shop import has_listing
from player_characters.selection import selected_character
from shops.buildings import FILLER_SHAPES
from shops.buy_rules import buy_terms
from shops.disenchant import removable_rows
from shops.enchant_lines import enchant_price, live_lines, offers_enchanting
from shops.first_steps import mark_shop_checked
from shops.greetings import club_today, greeting_for, record_visit
from shops.models import FavoriteShop, Shop, ShopStock
from shops.scenery import town_scene
from shops.services import (
    closing_soon_on,
    is_open,
    is_sold_out,
    leave_notice,
    leaves_street_on,
    percent_price,
    sell_price,
    shop_sort_key,
    sold_out_shop_ids,
)
from shops.services import open_shops as open_shops
from shops.shelves import group_rows
from shops.street_kinds import street_kind_enabled
from shops.town import KINDS, STREET_ROW, slot_gap, town_lots, town_places
from shops.view_mode import DEFAULT_VIEW, SHELVES, chosen_view, current_view, remember_view

MAX_RECENT_SHOPS = 10


def add_recent_shop(request, shop_id):
    """Add a shop to the character's recent shops in session."""
    character = selected_character(request)
    if not character:
        return
    session_key = f"wm_recent_shops_{character.pk}"
    recent = list(request.session.get(session_key, []))
    # Remove if already present
    recent = [sid for sid in recent if sid != shop_id]
    # Add to front
    recent.insert(0, shop_id)
    # Limit to max
    if len(recent) > MAX_RECENT_SHOPS:
        recent = recent[:MAX_RECENT_SHOPS]
    request.session[session_key] = recent


def _parse_quantity(form, default=1):
    """Parse quantity from a bound form, falling back to raw form data.

    Returns ``default`` for an unbound form.
    """
    if not form.is_bound:
        return default
    if form.is_valid():
        return form.cleaned_data["quantity"]
    try:
        return max(int(form.data.get("quantity", 1)), 0)
    except (TypeError, ValueError):
        return 0


def _confirm_modal_context(character, shop, quantity, price, total, form, error, **extra):
    """Build the shared confirm-modal context and merge view-specific keys."""
    before = available_coins(character) if character else None
    after = before - total if character else None
    available = available_coins(character) if character else None
    context = {
        "shop": shop,
        "character": character,
        "quantity": quantity,
        "price": price,
        "total": total,
        "before": before,
        "after": after,
        "short": character is not None and after < 0,
        "form": form,
        "error": error,
        "available": available,
    }
    context.update(extra)
    return context


def _load_shop(view, shop_id, is_club_admin):
    shop = view.get_club_object_or_404(Shop, pk=shop_id)
    open_now = is_open(shop, timezone.localdate())
    if not open_now and not is_club_admin:
        raise Http404
    return shop, open_now


def _visible_rows(shop):
    stocks = (
        ShopStock.objects.filter(shop=shop, item__retired=False)
        .select_related("item__base_item", "item__enchantment", "shop")
        .prefetch_related("item__tags")
        .order_by("item__name", "bundle_units")
    )
    rows = list(stocks)
    for stock in rows:
        stock.price = sell_price(stock)
        stock.sold_out = stock.quantity == 0
    return rows


# STREET_ROW and slot_gap are re-exported from shops.town.
# Blank-lot filler shapes keep the original ten building keys (U253), so
# adding new building keys never changes an existing club's filler art.
SHAPE_KEYS = FILLER_SHAPES


def effective_gaps(shops, *, min_gap, max_gap):
    """Return the list of gaps before each shop in street order (all club shops)."""
    shops = sorted(shops, key=shop_sort_key)
    gaps = []
    prev = -1
    for s in shops:
        gaps.append(slot_gap(s.street_position, prev, min_gap=min_gap, max_gap=max_gap))
        prev = s.street_position
    return gaps


def street_lots(shops, stalls=(), *, min_gap=0, max_gap=2, stall_gap=1, per_row=STREET_ROW):
    """Lay out the street: club shops, then player stalls, padded to whole rows.

    Each lot is {"shop", "stall", "shape"}; empty lots have neither.
    """
    shops = sorted(shops, key=shop_sort_key)
    stalls = list(stalls)
    if not shops and not stalls:
        return []
    items, prev = [], -1
    for s in shops:
        gap = slot_gap(s.street_position, prev, min_gap=min_gap, max_gap=max_gap)
        items.extend([(None, None)] * gap)
        items.append((s, None))
        prev = s.street_position
    if stalls and shops:
        items.extend([(None, None)] * max(stall_gap, min_gap))
    for i, c in enumerate(stalls):
        if i:
            items.extend([(None, None)] * min_gap)
        items.append((None, c))
    size = -(-len(items) // per_row) * per_row
    items.extend([(None, None)] * (size - len(items)))
    return [
        {"shop": s, "stall": c, "shape": SHAPE_KEYS[(i * 7 + 3) % len(SHAPE_KEYS)]}
        for i, (s, c) in enumerate(items)
    ]


def street_stalls(club):
    """Open player shops in this club with something listed, by name then id.

    Returns ``[]`` when the stalls building kind (feature ``shops``) is off.
    """
    if not street_kind_enabled(club, "stall"):
        return []
    characters = (
        Character.objects.for_club(club)
        .filter(shop_open=True)
        .not_archived()
        .present()
        .order_by(Lower("name"), "id")
    )
    return [c for c in characters if has_listing(c)]


@method_decorator(club_member_required, name="dispatch")
class IndexView(ClubScopedMixin, CharacterContextMixin, ClubContextMixin, View):
    def _done_quest_ids(self, character):
        """Ids of quests the character finished and cannot repeat; one query, none without one."""
        if character is None:
            return set()
        from django.db.models import Count

        from quests.models import QuestCompletion

        rows = (
            QuestCompletion.objects.filter(
                character=character, quest__max_per_character__isnull=False
            )
            .values("quest", "quest__max_per_character")
            .annotate(n=Count("id"))
        )
        return {r["quest"] for r in rows if r["n"] >= r["quest__max_per_character"]}

    def _lot_badge(self, lot, windows, since, club_day, done_quests=frozenset()):
        if lot.shop is not None:
            opened, ends = windows.get(lot.shop.pk, (None, None))
            return badge(opened, ends, since, club_day)
        if lot.place is not None and lot.kind in {"quest", "downtime"}:
            obj = lot.place.obj
            done = lot.kind == "quest" and obj.pk in done_quests
            return badge(opened_on(obj, self.club), obj.end_date, since, club_day, done=done)
        return None

    def get(self, request, club_slug):
        mark_shop_checked(request)
        character = self.get_selected_character()

        # Get recent shop IDs from session storage
        recent_shop_ids = []
        favorite_shop_ids = set()
        favorite_stall_ids = set()
        if character:
            session_key = f"wm_recent_shops_{character.pk}"
            recent_shop_ids = request.session.get(session_key, [])
            # Get favorite shop IDs for current character
            shop_ct = ContentType.objects.get_for_model(Shop)
            stall_ct = ContentType.objects.get_for_model(Character)
            favorite_shop_ids = set(
                FavoriteShop.objects.for_club(self.club)
                .filter(character=character, content_type=shop_ct)
                .values_list("object_id", flat=True)
            )
            favorite_stall_ids = set(
                FavoriteShop.objects.for_club(self.club)
                .filter(character=character, content_type=stall_ct)
                .values_list("object_id", flat=True)
            )

        # Determine active tab
        active_tab = request.GET.get("tab", "all")

        today = timezone.localdate()
        places = town_places(self.club, today)
        if active_tab in {"my_shops", "favorites"}:
            shop_ids = recent_shop_ids if active_tab == "my_shops" else favorite_shop_ids
            places = [
                place
                for place in places
                if place.visible and place.kind == "shop" and place.id in shop_ids
            ]

        shops = [place.obj for place in places if place.visible and place.kind == "shop"]
        windows = shop_windows(self.club, today, shops)
        for shop in shops:
            leaves = windows.get(shop.pk, (None, None))[1]
            shop.closing_soon_on = closing_soon_on(leaves, today)
            shop.leave_notice = leave_notice(leaves, today)

        # Compute sold_out for each shop (one batch query)
        sold_out_ids = sold_out_shop_ids(shops)
        for shop in shops:
            shop.sold_out = shop.pk in sold_out_ids

        all_stalls = street_stalls(self.club)
        stalls = all_stalls
        # Filter stalls for favorites tab
        if active_tab == "favorites":
            stalls = [stall for stall in stalls if stall.pk in favorite_stall_ids]

        # Kind filter (T9): enabled kinds for this club, then the union of the
        # kinds the player selected with repeated ?kind= values, deduped in
        # request order. Unknown, disabled and stale keys are ignored.
        enabled_kinds = [
            kind for kind in KINDS.values() if feature_enabled(self.club, kind.feature)
        ]
        enabled_keys = {kind.key for kind in enabled_kinds}
        selected_keys = []
        for key in request.GET.getlist("kind"):
            if key in enabled_keys and key not in selected_keys:
                selected_keys.append(key)
        if selected_keys:
            places = [place for place in places if place.kind in selected_keys]
            stalls = [stall for stall in stalls if "stall" in selected_keys]

        town_url = reverse("shops:index", args=[self.club.slug])

        def _query(tab, keys):
            params = [("tab", tab)]
            params.extend(("kind", key) for key in keys)
            return f"{town_url}?{urlencode(params, doseq=True)}"

        tab_urls = {name: _query(name, selected_keys) for name in ("all", "my_shops", "favorites")}
        kind_chips = []
        for kind in enabled_kinds:
            on = kind.key in selected_keys
            toggled = (
                [key for key in selected_keys if key != kind.key]
                if on
                else [*selected_keys, kind.key]
            )
            kind_chips.append({"kind": kind, "url": _query(active_tab, toggled), "selected": on})

        membership = getattr(request, "membership", None)
        since = since_day(membership, self.club)
        done_quests = self._done_quest_ids(character)
        club_day = club_today(self.club)
        lots = town_lots(
            places,
            stalls,
            min_gap=self.club.street_min_gap,
            max_gap=self.club.street_max_gap,
            stall_gap=self.club.street_stall_gap,
        )
        for lot in lots:
            if lot.shop is not None:
                lot.is_favorite = lot.shop.pk in favorite_shop_ids
            elif lot.stall is not None:
                lot.is_favorite = lot.stall.pk in favorite_stall_ids
            lot.whats_new_badge = self._lot_badge(lot, windows, since, club_day, done_quests)
        scene = town_scene(self.club, timezone.now())
        subtitle = f"{scene.label}."
        if scene.bunting:
            subtitle += " Session day: the bunting is up."
        header_links = []
        if feature_enabled(self.club, "goals"):
            header_links.append(
                {"url": reverse("goals:index", args=[self.club.slug]), "label": "Club goals"}
            )
        return render(
            request,
            "shops/browse/index.html",
            {
                "scene": scene,
                "subtitle": subtitle,
                "header_links": header_links,
                "has_buildings": any(not lot.is_blank for lot in lots),
                "lots": lots,
                "recent_shop_ids": recent_shop_ids,
                "active_tab": active_tab,
                "filter_count": int(active_tab in {"my_shops", "favorites"}) + len(selected_keys),
                "character": character,
                "enabled_kinds": enabled_kinds,
                "selected_kinds": [kind for kind in enabled_kinds if kind.key in selected_keys],
                "kind_chips": kind_chips,
                "tab_urls": tab_urls,
                "stall_line": street_kind_enabled(self.club, "stall"),
                "open_stalls": all_stalls,
                "show_sell_hint": bool(
                    character
                    and not character.is_dead
                    and not character.is_archived
                    and character.pk not in {s.pk for s in all_stalls}
                ),
            },
        )


def _buy_block(character):
    """Return the buy block reason and the claim link (both "" when buying is allowed)."""
    from django.utils.html import format_html

    from player_characters.life import buy_block_reason, inventory_lock_reason, inventory_lock_url

    reason = buy_block_reason(character) if character else ""
    link = ""
    if reason and reason == inventory_lock_reason(character):
        url = inventory_lock_url(character)
        if url:
            link = format_html(
                '<a class="wm-lock-link" href="{}">Claim your starting items</a>', url
            )
    return reason, link


def _tag_names(tags):
    return ", ".join(sorted((t.name for t in tags), key=str.lower))


def _applies_to(enchantment):
    """The enchantment's tag conditions in plain words."""
    parts = []
    if enchantment.require_any.all():
        parts.append(f"Any of: {_tag_names(enchantment.require_any.all())}")
    if enchantment.require_all.all():
        parts.append(f"All of: {_tag_names(enchantment.require_all.all())}")
    if enchantment.require_none.all():
        parts.append(f"Not: {_tag_names(enchantment.require_none.all())}")
    return ". ".join(parts) or "Any non-magic item"


def _enchanting_rows(shop):
    """The shop's live enchantment lines, annotated for display."""
    lines = list(
        live_lines(shop).prefetch_related(
            "enchantment__require_all", "enchantment__require_any", "enchantment__require_none"
        )
    )
    if not lines:
        return []
    kinds_by_pk = stacked_kinds(shop.club, [line.enchantment for line in lines])
    for line in lines:
        enchantment = line.enchantment
        line.result_name = enchantment.name_pattern.replace(BASE_PLACEHOLDER, "Item")
        line.price = enchant_price(line)
        line.sold_out = line.quantity == 0
        line.applies_to = _applies_to(enchantment)
        kinds = kinds_by_pk[enchantment.pk]
        if kinds == {True}:
            line.price_unit = "per unit"
        elif kinds == {True, False}:
            line.price_unit = "mixed"
        else:
            line.price_unit = ""
    return lines


def _enchanting_context(character, lines):
    reason, link = _buy_block(character)
    return {
        "enchant_lines": lines,
        "has_enchant_lines": bool(lines),
        "buy_block_reason": reason,
        "buy_block_link": link,
    }


def _all_sold_out(rows, lines):
    return is_sold_out([r.quantity for r in rows] + [line.quantity for line in lines])


def _stock_context(character, shop, rows=None, view_mode=None):
    """Build the stock fragment context: rows annotated with afford/need, plus coin balance.

    `need_more` = max(0, price - available). `affordable` = price <= available.
    Uses available coins (owned minus held) so the cue matches what buy() accepts.
    Dead/archived characters get no balance, no cue, no afford annotation.
    In shelves mode ``shelves`` is the grouped ``Shelves`` result; ``rows`` stays
    the flat list so the table view and ``all_sold_out`` keep working.
    The buy block reason and claim link are computed once per render.
    """
    if rows is None:
        rows = _visible_rows(shop)
    if view_mode is None:
        view_mode = DEFAULT_VIEW
    shelves = group_rows(rows, shop.ordered_departments()) if view_mode == SHELVES else None

    reason, link = _buy_block(character)

    if not (view_mode == SHELVES and shelves):
        with_preview = containers_with_preview([stock.item for stock in rows])
        for stock in rows:
            stock.has_loot_preview = stock.item.pk in with_preview

    if character is None or not can_buy(character):
        return {
            "rows": rows,
            "shelves": shelves,
            "stock_character": None,
            "stock_coins": None,
            "view_mode": view_mode,
            "buy_block_reason": reason,
            "buy_block_link": link,
        }

    from player_characters.inventory import coin_summary

    coins = coin_summary(character)
    available = coins.available
    for stock in rows:
        price = stock.price
        if stock.sold_out:
            stock.need_more = 0
            stock.affordable = False
        else:
            stock.need_more = max(0, price - available)
            stock.affordable = price <= available
    return {
        "rows": rows,
        "shelves": shelves,
        "stock_character": character,
        "stock_coins": coins,
        "view_mode": view_mode,
        "buy_block_reason": reason,
        "buy_block_link": link,
    }


def _inventory_context(character, shop):
    if character is None:
        return {"inventory_character": None}
    from player_characters.inventory import coin_summary, inventory_rows
    from player_characters.junk import junk_rows, junk_value, junk_value_at
    from player_characters.sheet import inventory_values

    rows = inventory_rows(character)
    prefetch_related_objects([r.item for r in rows], "tags")
    junk = junk_rows(character)
    junk_qty = {j.item.pk: j.quantity for j in junk}
    row_values = inventory_values(rows)
    terms = buy_terms(shop, [r.item for r in rows])
    priced = [
        {
            "item": r.item,
            "owned": r.owned,
            "available": r.available,
            "junk": junk_qty.get(r.item.pk, 0),
            "price": percent_price(r.item.value_cp, terms[r.item.pk]),
            "weight_text": v["weight_text"],
            "weight_hundredths": v["weight_hundredths"],
            "weight_rate_text": v["weight_rate_text"],
        }
        for r, v in zip(rows, row_values, strict=False)
        if terms[r.item.pk] is not None
    ]
    hidden = len(rows) - len(priced)
    can_remove = offers_enchanting(shop) and not buy_block_reason(character)
    if can_remove:
        removals = {r.item.pk: r for r in removable_rows(character, shop)}
        for row in priced:
            row["removal"] = removals.get(row["item"].pk)
    junk_terms = buy_terms(shop, [j.item for j in junk])
    sell_reason = sell_block_reason(character)
    return {
        "inventory_can_remove": can_remove,
        "inventory_has_junk": bool(junk),
        "inventory_junk_value": junk_value(character, junk),
        "inventory_junk_value_at": junk_value_at(character, shop, junk),
        "inventory_character": character,
        "inventory_coins": coin_summary(character),
        "inventory_rows": priced,
        "inventory_hidden": hidden,
        "inventory_junk_buyable": any(v is not None for v in junk_terms.values()),
        "inventory_has_holds": any(r.held for r in rows),
        "inventory_sell_reason": sell_reason,
    }


@method_decorator(club_member_required, name="dispatch")
class ShopDetailView(
    ClubScopedMixin, PermissionMixin, CharacterContextMixin, ClubContextMixin, View
):
    def get(self, request, club_slug, shop_id):
        is_admin = self.is_club_admin(request.user, self.club)
        shop, open_now = _load_shop(self, shop_id, is_admin)
        rows = _visible_rows(shop)
        lines = _enchanting_rows(shop)
        context = {
            "shop": shop,
            "is_open": open_now,
            "rows": rows,
            "enchant_lines": lines,
            "has_enchant_lines": bool(lines),
            "all_sold_out": _all_sold_out(rows, lines),
        }
        if open_now:
            today = timezone.localdate()
            leaves = leaves_street_on(shop, today)
            context["leave_notice"] = leave_notice(leaves, today)
        character = self.get_selected_character()
        view_mode = current_view(request)
        context.update(_stock_context(character, shop, rows, view_mode=view_mode))
        context["shop_url"] = reverse("shops:detail", args=[club_slug, shop.pk])
        context.update(_inventory_context(character, shop))
        context["view_mode"] = view_mode
        # An htmx GET (the inventory refresh) must not eat the sale flag
        # before the greeting fragment reads it.
        context["greeting"] = greeting_for(request, shop, character, consume=not is_htmx(request))
        context["can_edit_lines"] = is_admin or self.is_game_master(request.user, self.club)
        record_visit(shop, character)
        response = render_modal_or_page(
            request, "shops/browse/_detail_fragment.html", "shops/browse/detail.html", context
        )
        return remember_view(request, response)


@method_decorator(club_member_required, name="dispatch")
class StockFragmentView(ClubScopedMixin, PermissionMixin, ClubContextMixin, View):
    def get(self, request, club_slug, shop_id):
        is_admin = self.is_club_admin(request.user, self.club)
        shop, open_now = _load_shop(self, shop_id, is_admin)
        rows = _visible_rows(shop)
        lines = _enchanting_rows(shop)
        context = {
            "shop": shop,
            "is_open": open_now,
            "rows": rows,
            "enchant_lines": lines,
            "has_enchant_lines": bool(lines),
            "all_sold_out": _all_sold_out(rows, lines),
        }
        character = selected_character(request)
        view_mode = current_view(request)
        context.update(_stock_context(character, shop, rows, view_mode=view_mode))
        context["shop_url"] = reverse("shops:detail", args=[club_slug, shop.pk])
        context["view_mode"] = view_mode
        response = render(request, "shops/browse/_stock.html", context)
        if chosen_view(request) and rows:
            switch = render_to_string(
                "shops/browse/_view_switch.html",
                {"club": self.club, "shop": shop, "view_mode": view_mode, "oob": True},
                request=request,
            )
            response.content += switch.encode(response.charset)
        return remember_view(request, response)


@method_decorator(club_member_required, name="dispatch")
class GreetingFragmentView(ClubScopedMixin, PermissionMixin, ClubContextMixin, View):
    def get(self, request, club_slug, shop_id):
        is_admin = self.is_club_admin(request.user, self.club)
        shop, _open_now = _load_shop(self, shop_id, is_admin)
        greeting = greeting_for(request, shop, selected_character(request), consume=True)
        return render(request, "shops/browse/_greeting.html", {"shop": shop, "greeting": greeting})


@method_decorator(club_member_required, name="dispatch")
class EnchantingFragmentView(ClubScopedMixin, PermissionMixin, ClubContextMixin, View):
    def get(self, request, club_slug, shop_id):
        is_admin = self.is_club_admin(request.user, self.club)
        shop, open_now = _load_shop(self, shop_id, is_admin)
        context = {"shop": shop, "is_open": open_now}
        context.update(_enchanting_context(selected_character(request), _enchanting_rows(shop)))
        return render(request, "shops/browse/_enchanting.html", context)


@method_decorator(club_member_required, name="dispatch")
class FavoriteToggleView(ClubScopedMixin, CharacterContextMixin, ClubContextMixin, View):
    """Toggle favorite for a shop or player stall via htmx POST."""

    def post(self, request, club_slug, shop_id=None, character_id=None):
        character = self.get_selected_character()
        if not character:
            return HttpResponse(status=403)

        # Determine if this is a club shop or player stall
        if shop_id is not None:
            # Club shop
            shop = self.get_club_object_or_404(Shop, pk=shop_id)
            content_object = shop
            object_type = "shop"
        elif character_id is not None:
            # Player stall
            stall = self.get_club_object_or_404(Character, pk=character_id)
            if not stall.shop_open or not has_listing(stall):
                raise Http404
            content_object = stall
            object_type = "stall"
        else:
            raise Http404

        # Toggle favorite
        ct = ContentType.objects.get_for_model(content_object)
        favorite, created = FavoriteShop.objects.get_or_create(
            character=character,
            content_type=ct,
            object_id=content_object.pk,
        )
        if not created:
            favorite.delete()
            is_favorite = False
            message = "Removed from favorites"
        else:
            is_favorite = True
            message = "Added to favorites"

        # Return updated star button partial
        context = {
            "is_favorite": is_favorite,
            "lot": {
                "shop": content_object if object_type == "shop" else None,
                "stall": content_object if object_type == "stall" else None,
            },
            "club": self.club,
            "character": character,
        }
        response = render(request, "shops/browse/_star_button.html", context)
        return set_hx_headers(response, trigger={"toast": {"message": message, "type": "success"}})

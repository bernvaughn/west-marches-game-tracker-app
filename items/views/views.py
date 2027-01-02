from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.html import format_html
from django.views import View
from django.views.decorators.http import require_POST

from accounts.htmx import htmx_or_redirect, hx_response, is_htmx, render_modal_or_page
from accounts.mixins import ClubContextMixin, ClubScopedMixin, PermissionMixin
from accounts.permissions import (
    admin_or_gm_required,
    can_see_gm_details,
    club_admin_required,
    club_member_required,
)
from accounts.plan_limits import LimitReached, require_room
from accounts.scoping import club_get_object_or_404
from character_options.editions import club_edition
from core.numbers import int_or
from core.redirects import safe_next_url
from ledger.coins import CP_PER_GP, CP_PER_PP, CP_PER_SP
from play_sessions.core import club_today
from player_characters.item_cards import CARD_CAP, CARDS_PER_SHEET, build_cards, chunk, too_many
from shops.add_to_shop import add_to_shop_link, stocking_shops
from starting_equipment.magic import (
    ItemNotPickable,
    StaleDecision,
    decide_request,
    pickable_enchantments,
)
from starting_equipment.models import MagicItemRequest

from ..availability import available_item_ids
from ..availability import where_to_buy as find_where_to_buy
from ..containers import loot_preview, validate_container_config
from ..enchanting import GeneratedItemLocked, ensure_hand_editable, is_generated
from ..forms import ConvertToStackedForm, ItemForm, RetireForm, SlotFormSet
from ..limits import plan_notice
from ..listing import ItemListFilter
from ..magic_types import NONE_LABEL, MagicType
from ..models import Enchantment, Item, ItemTag
from ..rarity import Rarity
from ..references import reference_items
from ..replacement import (
    ReplacementError,
    ReplacementSpec,
    check_replacement,
    replacement_preview,
    retire_with_replacement,
)
from ..services import (
    GatedReferenceError,
    StackedConversionError,
    conversion_preview,
    convert_to_stacked,
    delete_or_retire,
)
from ..usage import ownership_counts
from . import sheet_export, sheet_grid, sheet_import
from .tags import BULK_TAG_LIMIT

PAGE_SIZE = 50


@method_decorator(club_member_required, name="dispatch")
class IndexView(ClubScopedMixin, PermissionMixin, View):
    def get(self, request, club_slug):
        is_admin = self.is_club_admin(request.user, request.club)
        is_gm = self.is_game_master(request.user, request.club)
        f = ItemListFilter.from_request(request, is_admin)
        items = f.items
        q = f.q
        show_retired = f.show_retired
        show_counts = is_admin or is_gm
        sheet_links = (
            [
                link
                for fn in (
                    sheet_export.header_link,
                    sheet_import.header_link,
                    sheet_grid.header_link,
                )
                if (link := fn(request, f))
            ]
            if is_admin
            else []
        )

        paginator = Paginator(items, PAGE_SIZE)
        page_obj = paginator.get_page(request.GET.get("page"))
        page_items = list(page_obj.object_list)
        # Compute page-only counts
        ids = [i.pk for i in page_items]
        counts = ownership_counts(request.club, item_ids=ids) if show_counts else {}
        for_sale = available_item_ids(request.club, club_today(request.club), item_ids=ids)
        for i in page_items:
            i.for_sale = i.pk in for_sale
            own = counts.get(i.pk)
            i.owner_count = own.characters if own else 0
            i.held_total = own.held if own else 0
        result_count = paginator.count
        searching = bool(q)
        empty_text = f'No items match "{q}".' if searching else "No items."
        # Tag options for filter UI: active tags of the club, plus any selected retired tag
        tag_options = ItemTag.objects.filter(club=request.club, retired=False)
        if f.tag_ids:
            selected_retired = ItemTag.objects.filter(
                club=request.club, pk__in=f.tag_ids, retired=True
            )
            tag_options = tag_options | selected_retired
        tag_options = tag_options.distinct()

        return render(
            request,
            "items/index.html",
            {
                "items": page_items,
                "is_admin": is_admin,
                "is_game_master": is_gm,
                "show_retired": show_retired,
                "show_counts": show_counts,
                "magic_type": f.magic_type,
                "magic_types": [("none", NONE_LABEL), *MagicType.choices],
                "retired_qs": f.retired_qs,
                "hide_retired_qs": f.hide_retired_qs,
                "weight_sort": f.weight_sort,
                "weight_asc_url": f.weight_asc_url,
                "weight_desc_url": f.weight_desc_url,
                "weight_off_url": f.weight_off_url,
                "no_weight": f.no_weight,
                "active_filter_count": f.active_filter_count,
                "q": q,
                "result_count": result_count,
                "searching": searching,
                "clear_url": f.clear_url,
                "empty_text": empty_text,
                "tag_options": tag_options,
                "selected_tag_ids": f.tag_ids,
                "sheet_links": sheet_links,
                "bulk_tags": (
                    ItemTag.objects.filter(club=request.club, retired=False).order_by("name")
                    if is_admin
                    else ItemTag.objects.none()
                ),
                "bulk_tag_limit": BULK_TAG_LIMIT,
                "table_cols": 6 + (2 if show_counts else 0) + (1 if is_admin else 0),
                "page_obj": page_obj,
                "page_range": list(
                    page_obj.paginator.get_elided_page_range(
                        page_obj.number, on_each_side=2, on_ends=1
                    )
                ),
            },
        )


@method_decorator(club_member_required, name="dispatch")
class WhereToBuyView(ClubScopedMixin, PermissionMixin, View):
    def get(self, request, club_slug, pk):
        item = self.get_club_object_or_404(Item, pk=pk)
        if item.retired and not self.is_club_admin(request.user, request.club):
            raise Http404
        offers = find_where_to_buy(request.club, item, club_today(request.club), request.user)
        return render_modal_or_page(
            request,
            "items/_where_to_buy_modal.html",
            "items/where_to_buy.html",
            {"item": item, "offers": offers},
        )


def _membership_holds_item(membership, item):
    """True if ``membership`` has a positive quantity of ``item`` in the ledger."""
    from django.db import models

    from ledger.models import LedgerLine

    total = (
        LedgerLine.objects.filter(
            entry__character__owner=membership,
            item=item,
        )
        .aggregate(total=models.Sum("quantity"))
        .get("total")
    )
    return (total or 0) > 0


def _loot_rows(request, item):
    """Return loot preview rows for a container item, or None if not a container."""
    if not item.is_container:
        return None
    return loot_preview(item, can_see_gm_details(request.user, request.club))


def _viewable_item_or_404(view, request, pk):
    """Return ``(item, is_admin)`` for an item the member may see, else raise 404."""
    qs = Item.objects.for_club(request.club).select_related("base_item", "enchantment")
    item = view.get_club_object_or_404(Item, pk=pk, queryset=qs)
    is_admin = view.is_club_admin(request.user, request.club)
    if item.retired and not is_admin and not _membership_holds_item(request.membership, item):
        raise Http404
    return item, is_admin


@method_decorator(club_member_required, name="dispatch")
class DetailView(ClubScopedMixin, PermissionMixin, View):
    def get(self, request, club_slug, pk):
        item, is_admin = _viewable_item_or_404(self, request, pk)
        context = {"item": item, "is_admin": is_admin, "loot_rows": _loot_rows(request, item)}
        if is_admin:
            context["add_to_shop"] = add_to_shop_link(request.club, item)
            context["stocking_shops"] = list(stocking_shops(item))
        return render(request, "items/detail.html", context)


@method_decorator(club_member_required, name="dispatch")
class DetailsModalView(ClubScopedMixin, PermissionMixin, View):
    def get(self, request, club_slug, pk):
        item, is_admin = _viewable_item_or_404(self, request, pk)
        return render_modal_or_page(
            request,
            "items/_details_modal.html",
            "items/detail.html",
            {"item": item, "is_admin": is_admin, "loot_rows": _loot_rows(request, item)},
        )


@method_decorator(club_member_required, name="dispatch")
class LootPreviewView(ClubScopedMixin, PermissionMixin, View):
    """The rows of a container's contents, loaded when a person opens the preview."""

    def get(self, request, club_slug, pk):
        item, _is_admin = _viewable_item_or_404(self, request, pk)
        rows = _loot_rows(request, item)
        if rows is None:
            raise Http404
        return render(request, "components/loot_rows.html", {"rows": rows})


def _form_view(request, instance):
    return _item_form_view(request, instance)


def _slot_formset(request, instance, data=None):
    return SlotFormSet(
        data, instance=instance, prefix="slots", club=request.club, container=instance
    )


def _render_form(request, form, item, slot_formset, container_errors=None, convert_url=None):
    context = {
        "form": form,
        "item": item,
        "slot_formset": slot_formset,
        "container_errors": container_errors,
    }
    if convert_url is not None:
        context["convert_url"] = convert_url
    return render(request, "items/form.html", context)


def _save_container(item, slot_formset):
    """Write the slot and option rows. Call inside a transaction."""
    for slot_form in slot_formset.forms:
        if slot_formset._should_delete_form(slot_form) and slot_form.instance.pk:
            slot_form.instance.delete()
    for slot_form in slot_formset.kept_forms():
        slot = slot_form.save(commit=False)
        slot.container = item
        slot.save()
        opts = slot_form.options
        for opt_form in opts.forms:
            if opts._should_delete_form(opt_form) and opt_form.instance.pk:
                opt_form.instance.delete()
        for opt_form in opts.kept_forms():
            option = opt_form.save(commit=False)
            option.slot = slot
            option.save()


def _convert_url(request, item):
    """URL of the convert page for a saved, non-container, non-stacked item."""
    if not item.pk or item.is_container or item.is_stacked:
        return None
    return reverse("items:convert", args=[request.club.slug, item.pk])


def _item_form_view(request, instance):
    """Edit form view with the container config formsets."""
    form = ItemForm(request.POST or None, instance=instance, club=request.club)
    has_container_ui = instance.pk is not None
    convert_url = _convert_url(request, instance)

    if request.method != "POST":
        slot_formset = _slot_formset(request, instance) if has_container_ui else None
        return _render_form(request, form, instance, slot_formset, convert_url=convert_url)

    if has_container_ui and "add_slot" in request.POST:
        return _handle_add_slot(request, instance, form)
    if has_container_ui and "add_option" in request.POST:
        return _handle_add_option(request, instance, form)

    slot_formset = _slot_formset(request, instance, request.POST) if has_container_ui else None
    if not form.is_valid():
        return _render_form(request, form, instance, slot_formset, convert_url=convert_url)

    # Toggle off: skip the formsets. Existing slots stay in the DB, inert.
    is_container = bool(form.cleaned_data.get("is_container"))
    if is_container and slot_formset is not None and not slot_formset.is_valid():
        return _render_form(request, form, instance, slot_formset, convert_url=convert_url)

    try:
        with transaction.atomic():
            item = form.save()
            if is_container and slot_formset is not None:
                _save_container(item, slot_formset)
                validate_container_config(item)
    except ValidationError as e:
        # The rollback undid every write. Rebuild the forms from POST and reload the item.
        instance.refresh_from_db()
        form = ItemForm(request.POST, instance=instance, club=request.club)
        slot_formset = _slot_formset(request, instance, request.POST)
        return _render_form(
            request, form, instance, slot_formset, e.messages, convert_url=convert_url
        )

    messages.success(request, f"Saved {item.name}.")
    return redirect("items:detail", club_slug=request.club.slug, pk=item.pk)


def _handle_add_slot(request, instance, form):
    """Handle 'add slot': append a slot with one blank option row and re-render."""
    post = request.POST.copy()
    index = _non_negative_int(post.get("slots-TOTAL_FORMS"))
    post["slots-TOTAL_FORMS"] = str(index + 1)
    post.setdefault("slots-INITIAL_FORMS", "0")
    new = f"slots-{index}"
    post[f"{new}-chance_pct"] = "100"
    post[f"{new}-position"] = "0"
    post[f"{new}-opts-TOTAL_FORMS"] = "1"
    post[f"{new}-opts-INITIAL_FORMS"] = "0"
    post[f"{new}-opts-0-qty_min"] = "1"
    post[f"{new}-opts-0-qty_max"] = "1"
    post[f"{new}-opts-0-weight"] = "1"
    return _render_form(request, form, instance, _slot_formset(request, instance, post))


def _handle_add_option(request, instance, form):
    """Handle 'add option': append an option row to one slot and re-render."""
    post = request.POST.copy()
    slot_index = _non_negative_int(post.get("add_option"))
    prefix = f"slots-{slot_index}-opts"
    index = _non_negative_int(post.get(f"{prefix}-TOTAL_FORMS"))
    post[f"{prefix}-TOTAL_FORMS"] = str(index + 1)
    if not post.get(f"{prefix}-INITIAL_FORMS"):
        post[f"{prefix}-INITIAL_FORMS"] = "0"
    post[f"{prefix}-{index}-qty_min"] = "1"
    post[f"{prefix}-{index}-qty_max"] = "1"
    post[f"{prefix}-{index}-weight"] = "1"
    return _render_form(request, form, instance, _slot_formset(request, instance, post))


def _safe_next(request):
    return safe_next_url(request, request.POST.get("next") or request.GET.get("next"))


def _with_item(target, pk):
    parts = urlsplit(target)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k != "item"] + [("item", str(pk))]
    return urlunsplit(("", "", parts.path, urlencode(query), parts.fragment))


def _non_negative_int(raw):
    return max(int_or(raw, 0), 0)


@method_decorator(club_admin_required, name="dispatch")
class ReferencesView(ClubScopedMixin, View):
    def get(self, request, club_slug):
        g = request.GET
        value_cp = (
            _non_negative_int(g.get("value_pp")) * CP_PER_PP
            + _non_negative_int(g.get("value_gp")) * CP_PER_GP
            + _non_negative_int(g.get("value_sp")) * CP_PER_SP
            + _non_negative_int(g.get("value_cp"))
        )
        band = g.get("rarity", "")
        if band not in Rarity.values:
            band = ""
        items = reference_items(
            request.club,
            band,
            value_cp,
            g.get("ref_q", ""),
            exclude_pk=_non_negative_int(g.get("exclude")) or None,
        )
        return render(request, "items/_references.html", {"items": items})


def _load_magic_request(request, pk):
    magic_request = club_get_object_or_404(request, MagicItemRequest, pk=pk)
    if magic_request.status != MagicItemRequest.Status.PENDING:
        raise Http404("This request has already been decided.")
    return magic_request


def _request_item_form(request, magic_request, data=None, initial=None):
    """Build the ItemForm for a magic request: no separate starting-equipment box."""
    form = ItemForm(
        data,
        club=request.club,
        locked_rarity=magic_request.slot.rarity,
        initial=initial,
    )
    form.fields.pop("no_starting_equipment", None)
    return form


def _magic_offer(request):
    return "all" if request.POST.get("magic_offer") == "all" else "one"


def _render_create(request, form, next_url, magic_request, error=None, extra=None):
    ctx = {"form": form, "item": None, "next_url": next_url, "magic_request": magic_request}
    if magic_request is not None:
        ctx["magic_offer"] = _magic_offer(request)
    if error is not None:
        ctx["error"] = error
    if extra:
        ctx.update(extra)
    return render_modal_or_page(request, "items/_form_modal.html", "items/form.html", ctx)


def _grant_enchanted_base(request, magic_request, base_pk, enchantment_pk, choice, next_url):
    """Grant a base item plus an enchantment to the request's character."""

    def fail(message):
        form = _request_item_form(request, magic_request)
        return _render_create(request, form, next_url, magic_request, error=message)

    try:
        base = Item.objects.for_club(request.club).get(pk=base_pk)
    except Item.DoesNotExist:
        return fail("Base item not found.")
    try:
        enchantment = Enchantment.objects.for_club(request.club).get(pk=enchantment_pk)
    except Enchantment.DoesNotExist:
        return fail("Enchantment not found.")
    try:
        with transaction.atomic():
            decide_request(
                magic_request,
                request.user,
                approve=True,
                base=base,
                enchantment=enchantment,
                choice=choice,
            )
    except StaleDecision:
        return fail("This request has already been decided.")
    except ItemNotPickable as exc:
        return fail(str(exc))
    except LimitReached as exc:
        messages.error(request, plan_notice(exc))
        if is_htmx(request):
            return hx_response(refresh=True)
        return redirect("accounts:message_inbox", club_slug=request.club.slug)

    if is_htmx(request):
        return hx_response(
            trigger={
                "appModalClose": True,
                "inboxChanged": True,
                "itemCreated": {
                    "id": base.pk,
                    "name": f"{base.name} + {enchantment.name_pattern}",
                },
            }
        )
    messages.success(
        request,
        f"Granted {base.name} + {enchantment.name_pattern} to {magic_request.character.name}.",
    )
    return redirect("accounts:message_inbox", club_slug=request.club.slug)


def _save_and_decide(request, form, magic_request, next_url):
    """Save the item and approve the request in one transaction.

    "Only for <character>" (the default) flags the item so no other new
    character is offered it; "all" leaves it in the starting item picker.
    """
    personal = _magic_offer(request) == "one"
    form.cleaned_data["no_starting_equipment"] = personal
    try:
        with transaction.atomic():
            require_room(request.club, "items")
            item = form.save()
            decide_request(
                magic_request, request.user, approve=True, item=item, personal_item=personal
            )
    except LimitReached as exc:
        form.add_error(None, plan_notice(exc))
        return _render_create(request, form, next_url, magic_request)
    except StaleDecision:
        form.add_error(None, "This request has already been decided.")
        return _render_create(request, form, next_url, magic_request)
    except (ItemNotPickable, PermissionDenied) as e:
        form.add_error(None, str(e))
        return _render_create(request, form, next_url, magic_request)
    if is_htmx(request):
        return hx_response(
            trigger={
                "appModalClose": True,
                "inboxChanged": True,
                "itemCreated": {"id": item.pk, "name": item.name},
            }
        )
    messages.success(request, f"Item created and granted to {magic_request.character.name}.")
    return redirect("accounts:message_inbox", club_slug=request.club.slug)


@method_decorator(club_admin_required, name="dispatch")
class CreateView(ClubScopedMixin, View):
    def get(self, request, club_slug):
        next_url = _safe_next(request)
        magic_request_pk = request.GET.get("magic_request")
        magic_request = None
        locked_rarity = None
        initial = {}
        extra = None
        if magic_request_pk:
            magic_request = _load_magic_request(request, magic_request_pk)
            locked_rarity = magic_request.slot.rarity
            initial = {
                "name": magic_request.name,
                "description": magic_request.description,
                "magic_type": magic_request.magic_type,
            }
            extra = {"enchantments": pickable_enchantments(request.club, locked_rarity)}
            form = _request_item_form(request, magic_request, initial=initial)
            return _render_create(request, form, next_url, magic_request, extra=extra)
        form = ItemForm(club=request.club, locked_rarity=locked_rarity, initial=initial)
        return _render_create(request, form, next_url, magic_request, extra=extra)

    def post(self, request, club_slug):
        next_url = _safe_next(request)
        magic_request_pk = request.POST.get("magic_request") or request.GET.get("magic_request")
        magic_request = None
        locked_rarity = None
        if magic_request_pk:
            magic_request = _load_magic_request(request, magic_request_pk)
            locked_rarity = magic_request.slot.rarity

        # Base plus enchantment grant: skip item creation form, grant directly
        base_pk = request.POST.get("base")
        enchantment_pk = request.POST.get("enchantment")
        choice = request.POST.get("choice", "").strip()
        if base_pk and enchantment_pk and magic_request:
            return _grant_enchanted_base(
                request, magic_request, base_pk, enchantment_pk, choice, next_url
            )

        if magic_request:
            form = _request_item_form(request, magic_request, data=request.POST)
        else:
            form = ItemForm(request.POST, club=request.club, locked_rarity=locked_rarity)
        if not form.is_valid():
            return _render_create(request, form, next_url, magic_request)
        if magic_request:
            return _save_and_decide(request, form, magic_request, next_url)
        try:
            with transaction.atomic():
                require_room(request.club, "items")
                item = form.save()
        except LimitReached as exc:
            form.add_error(None, plan_notice(exc))
            return _render_create(request, form, next_url, magic_request)
        if is_htmx(request):
            trigger = {
                "appModalClose": True,
                "itemCreated": {"id": item.pk, "name": item.name},
            }
            return hx_response(trigger=trigger)
        if next_url:
            messages.success(request, f"Saved {item.name}.")
            return redirect(_with_item(next_url, item.pk))
        label, url = add_to_shop_link(request.club, item)
        messages.success(
            request, format_html('Saved {}. <a href="{}">{}</a>', item.name, url, label)
        )
        return redirect("items:detail", club_slug=request.club.slug, pk=item.pk)


@method_decorator(club_admin_required, name="dispatch")
class EditView(ClubScopedMixin, View):
    def get(self, request, club_slug, pk):
        item = self.get_club_object_or_404(Item, pk=pk)
        try:
            ensure_hand_editable(item)
        except GeneratedItemLocked as exc:
            messages.error(request, str(exc))
            return redirect("items:detail", club_slug=request.club.slug, pk=item.pk)
        return _form_view(request, item)

    def post(self, request, club_slug, pk):
        item = self.get_club_object_or_404(Item, pk=pk)
        try:
            ensure_hand_editable(item)
        except GeneratedItemLocked as exc:
            messages.error(request, str(exc))
            return redirect("items:detail", club_slug=request.club.slug, pk=item.pk)
        return _form_view(request, item)


@method_decorator(club_admin_required, name="dispatch")
class ConvertView(ClubScopedMixin, View):
    """Preview and confirm conversion of an item to stacked (story U124)."""

    def get(self, request, club_slug, pk):
        item = self.get_club_object_or_404(Item, pk=pk)
        try:
            ensure_hand_editable(item)
        except GeneratedItemLocked as exc:
            messages.error(request, str(exc))
            return redirect("items:detail", club_slug=request.club.slug, pk=item.pk)
        if item.is_stacked or item.is_container:
            return redirect("items:detail", club_slug=request.club.slug, pk=item.pk)
        form = ConvertToStackedForm(item=item)
        preview = conversion_preview(item)
        return render(
            request,
            "items/convert.html",
            {"item": item, "form": form, "preview": preview, "confirm": False},
        )

    def post(self, request, club_slug, pk):
        item = self.get_club_object_or_404(Item, pk=pk)
        try:
            ensure_hand_editable(item)
        except GeneratedItemLocked as exc:
            messages.error(request, str(exc))
            return redirect("items:detail", club_slug=request.club.slug, pk=item.pk)
        if item.is_stacked or item.is_container:
            return redirect("items:detail", club_slug=request.club.slug, pk=item.pk)
        confirm = request.POST.get("confirm") == "1"
        form = ConvertToStackedForm(request.POST, item=item)
        if confirm:
            if not form.is_valid():
                preview = conversion_preview(item)
                return render(
                    request,
                    "items/convert.html",
                    {"item": item, "form": form, "preview": preview, "confirm": True},
                )
            try:
                convert_to_stacked(
                    item,
                    form.cleaned_data["factor"],
                    form.cleaned_data["unit_name"],
                    actor=request.user,
                    mark_srd_edit=True,
                )
            except StackedConversionError as exc:
                messages.error(request, str(exc))
                preview = conversion_preview(item)
                return render(
                    request,
                    "items/convert.html",
                    {"item": item, "form": form, "preview": preview, "confirm": True},
                )
            updated = len(conversion_preview(item).holders)
            messages.success(
                request, f"Converted {item.name} to stacked. {updated} character(s) updated."
            )
            return redirect("items:detail", club_slug=request.club.slug, pk=item.pk)
        # POST without confirm: validate, then show the confirm step.
        if not form.is_valid():
            preview = conversion_preview(item)
            return render(
                request,
                "items/convert.html",
                {"item": item, "form": form, "preview": preview, "confirm": False},
            )
        preview = conversion_preview(item)
        return render(
            request,
            "items/convert.html",
            {"item": item, "form": form, "preview": preview, "confirm": True},
        )


def _set_retired(view, pk, value, text):
    item = view.get_club_object_or_404(Item, pk=pk)
    if value:
        # Block retiring an item that gates an adventure choice.
        from ..services import _gate_choices, _gate_refusal_message

        if _gate_choices(item).exists():
            messages.error(view.request, _gate_refusal_message(item, "item"))
            return redirect("items:detail", club_slug=view.club.slug, pk=item.pk)
    if not value and is_generated(item):
        base = item.base_item
        enchantment = item.enchantment
        retired_parts = []
        if base.retired:
            retired_parts.append(f'base "{base.name}"')
        if enchantment.retired:
            retired_parts.append(f'enchantment "{enchantment.name_pattern}"')
        if retired_parts:
            messages.error(
                view.request,
                f'"{item.name}" is generated from {", ".join(retired_parts)}. '
                "Restore it only when both parts are active again.",
            )
            return redirect("items:detail", club_slug=view.club.slug, pk=item.pk)
    if not value and item.retired:
        try:
            require_room(view.club, "items")
        except LimitReached as exc:
            messages.error(view.request, plan_notice(exc))
            return redirect("items:detail", club_slug=view.club.slug, pk=item.pk)
    item.retired = value
    item.save(update_fields=["retired"])
    messages.success(view.request, f"{item.name} {text}.")
    return redirect("items:detail", club_slug=view.club.slug, pk=item.pk)


def _plural(n, one, many):
    return f"{n} {one}" if n == 1 else f"{n} {many}"


@method_decorator(club_admin_required, name="dispatch")
class RetireView(ClubScopedMixin, ClubContextMixin, View):
    """Retire an item, optionally swapping every copy to a replacement (U711)."""

    def _render(self, request, item, form, preview=None, replacement=None):
        ctx = {
            "club": request.club,
            "item": item,
            "form": form,
            "preview": preview,
            "replacement": replacement,
            "modal": is_htmx(request),
            "action": request.path,
            "page_title": f"Retire {item.name}",
        }
        return render_modal_or_page(request, "items/_retire_modal.html", "items/retire.html", ctx)

    def _already_retired(self, request, item):
        messages.error(request, f"{item.name} is already retired.")
        return htmx_or_redirect(request, reverse("items:detail", args=[request.club.slug, item.pk]))

    def get(self, request, club_slug, pk):
        item = self.get_club_object_or_404(Item, pk=pk)
        if item.retired:
            return self._already_retired(request, item)
        return self._render(request, item, RetireForm(club=request.club))

    def post(self, request, club_slug, pk):
        item = self.get_club_object_or_404(Item, pk=pk)
        if not request.POST.get("replace_with"):
            return _set_retired(self, pk, True, "retired")
        if item.retired:
            return self._already_retired(request, item)
        form = RetireForm(request.POST, club=request.club)
        if not form.is_valid() or form.cleaned_data["replace_with"] is None:
            return self._render(request, item, form)
        replacement = form.cleaned_data["replace_with"]
        spec = ReplacementSpec(item=replacement)
        if request.POST.get("confirm") != "1":
            try:
                check_replacement(request.club, item, spec)
            except ReplacementError as exc:
                form.add_error(None, str(exc))
                return self._render(request, item, form)
            preview = replacement_preview(request.club, item, spec)
            return self._render(request, item, form, preview, replacement)
        try:
            record = retire_with_replacement(request.club, item, spec, request.user)
        except ReplacementError as exc:
            form.add_error(None, str(exc))
            return self._render(request, item, form)
        copies = sum(h["quantity"] for h in record["holders"])
        messages.success(
            request,
            f"{item.name} retired. {_plural(copies, 'copy', 'copies')} "
            f"for {_plural(len(record['holders']), 'character', 'characters')} "
            f"{'is' if copies == 1 else 'are'} now {replacement.name}.",
        )
        return htmx_or_redirect(request, reverse("items:detail", args=[request.club.slug, item.pk]))


@method_decorator(club_admin_required, name="dispatch")
@method_decorator(require_POST, name="dispatch")
class RestoreView(ClubScopedMixin, ClubContextMixin, View):
    def post(self, request, club_slug, pk):
        return _set_retired(self, pk, False, "restored")


@method_decorator(club_admin_required, name="dispatch")
@method_decorator(require_POST, name="dispatch")
class DeleteView(ClubScopedMixin, View):
    def post(self, request, club_slug, pk):
        item = self.get_club_object_or_404(Item, pk=pk)
        name = item.name
        try:
            if delete_or_retire(item):
                messages.success(request, f"Deleted {name}.")
                return redirect("items:index", club_slug=request.club.slug)
            messages.warning(request, f"{name} is in use, so it was retired instead.")
            return redirect("items:detail", club_slug=request.club.slug, pk=item.pk)
        except GatedReferenceError as exc:
            messages.error(request, str(exc))
            return redirect("items:detail", club_slug=request.club.slug, pk=item.pk)


@method_decorator(admin_or_gm_required, name="dispatch")
class LootCardsPickerView(ClubScopedMixin, PermissionMixin, View):
    def get(self, request, club_slug):
        is_admin = self.is_club_admin(request.user, request.club)
        show_retired = is_admin and request.GET.get("retired") == "1"
        items = self.get_club_queryset(Item)
        if not show_retired:
            items = items.filter(retired=False)
        q = request.GET.get("q", "").strip()
        if q:
            items = items.filter(name__icontains=q)
        items = list(items)
        return render(
            request,
            "items/loot_cards_picker.html",
            {
                "items": items,
                "is_admin": is_admin,
                "show_retired": show_retired,
                "search_query": q,
                "retired_qs": "&retired=1" if show_retired else "",
            },
        )


@method_decorator(admin_or_gm_required, name="dispatch")
class LootCardsPrintView(ClubScopedMixin, PermissionMixin, View):
    def get(self, request, club_slug):
        copies = request.GET.get("copies", "type")
        if copies not in ("type", "item"):
            copies = "type"
        items = self.get_club_queryset(Item).filter(retired=False)
        pairs = []
        for item in items:
            qty = request.GET.get(f"qty_{item.pk}", "0")
            try:
                qty = max(int(qty), 0)
            except (TypeError, ValueError):
                qty = 0
            if qty > 0:
                pairs.append((item, qty))
        over = too_many(pairs, copies)
        cards = [] if over else build_cards(pairs, copies, edition=club_edition(request.club))
        sheets = [] if over else chunk(cards)
        empty_cells = range((-len(cards)) % CARDS_PER_SHEET) if not over else range(0)
        return render(
            request,
            "items/loot_cards_print.html",
            {
                "sheets": sheets,
                "cards": cards,
                "copies": copies,
                "too_many": over,
                "card_cap": CARD_CAP,
                "printed_on": club_today(request.club),
                "owner": None,
                "empty_cells": empty_cells,
                "layout": "grid",
            },
        )

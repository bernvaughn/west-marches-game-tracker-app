from fractions import Fraction
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q, F
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.db.models import F
from django.db.models.functions.comparison import Cast as CastExpression
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.decorators.http import require_POST

from accounts.htmx import hx_response, is_htmx, render_modal_or_page
from accounts.mixins import ClubContextMixin, ClubScopedMixin, PermissionMixin
from accounts.permissions import (
    admin_or_gm_required,
    can_see_gm_details,
    club_admin_required,
    club_member_required,
)
from accounts.plan_limits import LimitReached, require_room
from accounts.scoping import club_get_object_or_404
from ledger.coins import CP_PER_GP, CP_PER_PP, CP_PER_SP
from player_characters.item_cards import CARD_CAP, CARDS_PER_SHEET, build_cards, chunk, too_many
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
from ..forms import ConvertToStackedForm, ItemForm, SlotFormSet
from ..limits import plan_notice
from ..magic_types import NONE_LABEL, MagicType
from ..models import Enchantment, Item, ItemTag
from ..picker import search_items
from ..rarity import Rarity
from ..references import reference_items
from ..services import (
    GatedReferenceError,
    StackedConversionError,
    conversion_preview,
    convert_to_stacked,
    delete_or_retire,
)
from ..usage import ownership_counts
from ..weights import weight_per_unit_key
from .tags import BULK_TAG_LIMIT


@method_decorator(club_member_required, name="dispatch")
class IndexView(ClubScopedMixin, PermissionMixin, View):
    def get(self, request, club_slug):
        is_admin = self.is_club_admin(request.user, request.club)
        is_gm = self.is_game_master(request.user, request.club)
        show_retired = is_admin and request.GET.get("retired") == "1"
        no_weight = request.GET.get("no_weight") == "1"
        q = request.GET.get("q", "").strip()[:200]
        weight_sort = request.GET.get("weight", "")
        
        # Build base queryset with filters that don't depend on pagination
        items = self.get_club_queryset(Item)
        if not show_retired:
            items = items.filter(retired=False)
        magic_type = request.GET.get("magic_type", "")
        if magic_type == "none":
            items = items.filter(magic_type="")
        elif magic_type in MagicType.values:
            items = items.filter(magic_type=magic_type)
        else:
            magic_type = ""
        if no_weight:
            items = items.filter(weight_hundredth_lb__isnull=True)
        if q:
            matches = search_items(
                request.club,
                request.membership,
                q,
                include_retired=show_retired,
                limit=None,
                deep=True,
                include_gm_details=can_see_gm_details(request.user, request.club),
            )
            items = items.filter(pk__in=matches.values("pk"))
        # Tag filter
        tag_ids = request.GET.getlist("tag")
        valid_tag_ids = []
        if tag_ids:
            # Keep only valid ints, drop duplicates
            seen = set()
            for tid in tag_ids:
                try:
                    tid_int = int(tid)
                except (TypeError, ValueError):
                    continue
                if tid_int in seen:
                    continue
                seen.add(tid_int)
                valid_tag_ids.append(tid_int)
            if valid_tag_ids:
                # Valid tags for this club: active OR in-use (on at least one item)
                valid_tags = (
                    ItemTag.objects.filter(club=request.club, pk__in=valid_tag_ids)
                    .filter(Q(retired=False) | Q(items__isnull=False))
                    .distinct()
                )
                valid_tag_ids = list(valid_tags.values_list("pk", flat=True))
                # Apply AND filter: item must have ALL selected tags
                for tid in valid_tag_ids:
                    items = items.filter(tags=tid)
        # Annotate for database-level weight sorting
        if weight_sort == "asc":
            items = items.annotate(
                per_unit=CastExpression("weight_hundredth_lb", FloatField()) / F("weight_units")
            ).order_by(F("per_unit").asc(nulls_last=True), "name", "pk")
        elif weight_sort == "desc":
            items = items.annotate(
                per_unit=CastExpression("weight_hundredth_lb", FloatField()) / F("weight_units")
            ).order_by(F("per_unit").desc(nulls_last=True), "name", "pk")
        else:
            items = items.order_by("name", "pk")
        items = items.prefetch_related("tags")
        items = list(items)
        for_sale = available_item_ids(request.club, timezone.localdate(), [i.pk for i in []])  # placeholder, will be updated below
        show_counts = is_admin or is_gm
        counts = ownership_counts(request.club, [i.pk for i in []]) if show_counts else {}
        # Compute page-only counts after we have the paginated items
        # We'll do this after paginator is set up
        
        # Build filter parts: magic_type, no_weight, validated tags, q
        filter_parts = []
        if magic_type:
            filter_parts.append(("magic_type", magic_type))
        if no_weight:
            filter_parts.append(("no_weight", "1"))
        for tid in valid_tag_ids:
            filter_parts.append(("tag", str(tid)))
        if q:
            filter_parts.append(("q", q))

        # Sort links preserve filter parts + retired state
        def sort_url(sort_val):
            parts = list(filter_parts)
            if show_retired:
                parts.append(("retired", "1"))
            if sort_val:
                parts.append(("weight", sort_val))
            return "?" + urlencode(parts) if parts else ""

        weight_off_url = sort_url("")
        weight_asc_url = sort_url("asc")
        weight_desc_url = sort_url("desc")
        # Show retired link: template adds retired=1, retired_qs is filter parts only
        retired_qs = "&" + urlencode(filter_parts) if filter_parts else ""
        # Hide retired link: filter parts only (no retired=1)
        hide_retired_qs = "?" + urlencode(filter_parts) if filter_parts else ""
        # Clear link: retired=1 if currently showing retired, else empty
        clear_url = request.path + ("?retired=1" if show_retired else "")
        result_count = 0  # will be set after paginator
        searching = bool(q)
        empty_text = f'No items match "{q}".' if searching else "No items."
        # Tag options for filter UI: active tags of the club, plus any selected retired tag
        tag_options = ItemTag.objects.filter(club=request.club, retired=False)
        if valid_tag_ids:
            selected_retired = ItemTag.objects.filter(
                club=request.club, pk__in=valid_tag_ids, retired=True
            )
            tag_options = tag_options | selected_retired
        tag_options = tag_options.distinct()
        
        # Pagination setup
        PAGE_SIZE = 50
        paginator = Paginator(items, PAGE_SIZE)
        page_number = request.GET.get("page")
        try:
            page_obj = paginator.page(page_number)
        except PageNotAnInteger:
            page_obj = paginator.page(1)
        except EmptyPage:
            page_obj = paginator.page(paginator.num_pages)
        page_items = list(page_obj.object_list)
        # Compute page-only counts
        ids = [i.pk for i in page_items]
        counts = ownership_counts(request.club, ids) if show_counts else {}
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
        if valid_tag_ids:
            selected_retired = ItemTag.objects.filter(
                club=request.club, pk__in=valid_tag_ids, retired=True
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
                "magic_type": magic_type,
                "magic_types": [("none", NONE_LABEL), *MagicType.choices],
                "retired_qs": retired_qs,
                "hide_retired_qs": hide_retired_qs,
                "weight_sort": weight_sort,
                "weight_asc_url": weight_asc_url,
                "weight_desc_url": weight_desc_url,
                "weight_off_url": weight_off_url,
                "no_weight": no_weight,
                "active_filter_count": (
                    (1 if magic_type else 0) + (1 if no_weight else 0) + len(valid_tag_ids)
                ),
                "q": q,
                "result_count": result_count,
                "searching": searching,
                "clear_url": clear_url,
                "empty_text": empty_text,
                "tag_options": tag_options,
                "selected_tag_ids": valid_tag_ids,
                "bulk_tags": (
                    ItemTag.objects.filter(club=request.club, retired=False).order_by("name")
                    if is_admin
                    else ItemTag.objects.none()
                ),
                "bulk_tag_limit": BULK_TAG_LIMIT,
                "table_cols": 6 + (2 if show_counts else 0) + (1 if is_admin else 0),
                "page_obj": page_obj,
                "page_range": list(page_obj.paginator.get_elided_page_range(
                    page_obj.number, on_each_side=2, on_ends=1
                )),
            },
        )


@method_decorator(club_member_required, name="dispatch")
class WhereToBuyView(ClubScopedMixin, PermissionMixin, View):
    def get(self, request, club_slug, pk):
        item = self.get_club_object_or_404(Item, pk=pk)
        if item.retired and not self.is_club_admin(request.user, request.club):
            raise Http404
        offers = find_where_to_buy(request.club, item, timezone.localdate(), request.user)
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


@method_decorator(club_member_required, name="dispatch")
class DetailView(ClubScopedMixin, PermissionMixin, View):
    def get(self, request, club_slug, pk):
        qs = Item.objects.for_club(request.club).select_related("base_item", "enchantment")
        item = self.get_club_object_or_404(Item, pk=pk, queryset=qs)
        is_admin = self.is_club_admin(request.user, request.club)
        if item.retired and not is_admin and not _membership_holds_item(request.membership, item):
            raise Http404
        return render(
            request,
            "items/detail.html",
            {"item": item, "is_admin": is_admin, "loot_rows": _loot_rows(request, item)},
        )


@method_decorator(club_member_required, name="dispatch")
class DetailsModalView(ClubScopedMixin, PermissionMixin, View):
    def get(self, request, club_slug, pk):
        qs = Item.objects.for_club(request.club).select_related("base_item", "enchantment")
        item = self.get_club_object_or_404(Item, pk=pk, queryset=qs)
        is_admin = self.is_club_admin(request.user, request.club)
        if item.retired and not is_admin and not _membership_holds_item(request.membership, item):
            raise Http404
        return render_modal_or_page(
            request,
            "items/_details_modal.html",
            "items/detail.html",
            {"item": item, "is_admin": is_admin, "loot_rows": _loot_rows(request, item)},
        )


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
    index = _int(post.get("slots-TOTAL_FORMS"))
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
    slot_index = _int(post.get("add_option"))
    prefix = f"slots-{slot_index}-opts"
    index = _int(post.get(f"{prefix}-TOTAL_FORMS"))
    post[f"{prefix}-TOTAL_FORMS"] = str(index + 1)
    if not post.get(f"{prefix}-INITIAL_FORMS"):
        post[f"{prefix}-INITIAL_FORMS"] = "0"
    post[f"{prefix}-{index}-qty_min"] = "1"
    post[f"{prefix}-{index}-qty_max"] = "1"
    post[f"{prefix}-{index}-weight"] = "1"
    return _render_form(request, form, instance, _slot_formset(request, instance, post))


def _safe_next(request):
    target = request.POST.get("next") or request.GET.get("next")
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return target
    return None


def _with_item(target, pk):
    parts = urlsplit(target)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k != "item"] + [("item", str(pk))]
    return urlunsplit(("", "", parts.path, urlencode(query), parts.fragment))


def _int(raw):
    try:
        return max(int(raw), 0)
    except (TypeError, ValueError):
        return 0


@method_decorator(club_admin_required, name="dispatch")
class ReferencesView(ClubScopedMixin, View):
    def get(self, request, club_slug):
        g = request.GET
        value_cp = (
            _int(g.get("value_pp")) * CP_PER_PP
            + _int(g.get("value_gp")) * CP_PER_GP
            + _int(g.get("value_sp")) * CP_PER_SP
            + _int(g.get("value_cp"))
        )
        band = g.get("rarity", "")
        if band not in Rarity.values:
            band = ""
        items = reference_items(
            request.club,
            band,
            value_cp,
            g.get("ref_q", ""),
            exclude_pk=_int(g.get("exclude")) or None,
        )
        return render(request, "items/_references.html", {"items": items})


def _load_magic_request(request, pk):
    magic_request = club_get_object_or_404(request, MagicItemRequest, pk=pk)
    if magic_request.status != MagicItemRequest.Status.PENDING:
        raise Http404("This request has already been decided.")
    return magic_request


def _render_create(request, form, next_url, magic_request, error=None, extra=None):
    ctx = {"form": form, "item": None, "next_url": next_url, "magic_request": magic_request}
    if error is not None:
        ctx["error"] = error
    if extra:
        ctx.update(extra)
    return render_modal_or_page(request, "items/_form_modal.html", "items/form.html", ctx)


def _grant_enchanted_base(request, magic_request, base_pk, enchantment_pk, choice, next_url):
    """Grant a base item plus an enchantment to the request's character."""

    def fail(message):
        form = ItemForm(club=request.club, locked_rarity=magic_request.slot.rarity)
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
    """Save the item and approve the request in one transaction."""
    try:
        with transaction.atomic():
            require_room(request.club, "items")
            item = form.save()
            decide_request(magic_request, request.user, approve=True, item=item)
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
            }
            extra = {"enchantments": pickable_enchantments(request.club, locked_rarity)}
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
        messages.success(request, f"Saved {item.name}.")
        if next_url:
            return redirect(_with_item(next_url, item.pk))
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


@method_decorator(club_admin_required, name="dispatch")
@method_decorator(require_POST, name="dispatch")
class RetireView(ClubScopedMixin, ClubContextMixin, View):
    def post(self, request, club_slug, pk):
        return _set_retired(self, pk, True, "retired")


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
        cards = [] if over else build_cards(pairs, copies)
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
                "printed_on": timezone.localdate(),
                "owner": None,
                "empty_cells": empty_cells,
                "layout": "grid",
            },
        )

"""Picker endpoints for the shared item picker component.

``PickerSearchView`` renders the HTMX search-result fragment. The three JSON
endpoints below power the opt-in "Enchanted item" flow in the item picker
widget; consumer children (for example the magic starting slot modal) may call
them directly with ``rarity`` and ``starting`` instead of using the widget.

All endpoints live under ``/c/<club_slug>/items/picker/...``, are club scoped
(rows of another club answer 404) and are limited to club admins and GMs via
``admin_or_gm_required`` (a plain member gets 403).

- ``picker_enchantments`` — GET ``picker/enchantments/`` → JSON
  ``{"enchantments": [{"pk", "name_pattern", "label", "rarity", "rarity_label",
  "flat_cp", "flat_display", "choice_label", "choices", "description"}]}``.
  Active (not retired) enchantments of the club, ordered by name pattern.
  Optional query params: ``rarity=<value>`` keeps only that rarity;
  ``starting=1`` excludes ``no_starting_equipment`` enchantments.

- ``picker_enchantment_bases`` — GET ``picker/enchantments/<pk>/bases/`` → JSON
  ``{"bases": [{"pk", "name", "symbol", "name_preview", "value",
  "rarity_label"}]}``.
  Eligible base items for that enchantment (``items.enchanting.eligible_bases``),
  at most 30, ordered by name. ``q=<text>`` filters by name substring;
  ``starting=1`` also drops bases flagged ``no_starting_equipment``.
  ``name_preview`` is the generated item's name for that base and ``value``
  its formatted price. A retired or foreign-club enchantment answers 404.

- ``picker_enchantment_resolve`` — POST ``picker/enchantments/<pk>/resolve/``
  with form fields ``base=<item pk>`` and optional ``choice=<string>``
  (``starting=1`` when the caller is starting-only) → JSON
  ``{"pk", "name", "value", "symbol", "rarity_label"}`` of the generated item.
  It calls ``items.enchanting.get_or_create_generated_item``, so the same
  base + enchantment + choice always yields one item, and records the pick
  via ``items.picker.record_pick`` like a normal pick. Any
  ``EnchantingError`` (ineligible or retired base, retired enchantment, name
  clash, missing/invalid choice, starting-only refusal) answers 422 with
  ``{"error": "<user-facing message>"}`` and creates no item. A base or
  enchantment of another club answers 404.
"""

from types import SimpleNamespace

from django.http import JsonResponse
from django.shortcuts import render
from django.utils.decorators import method_decorator
from django.views import View

from accounts.mixins import ClubScopedMixin, PermissionMixin
from accounts.permissions import admin_or_gm_required, is_club_admin
from accounts.plan_limits import LimitReached
from ledger.coins import format_coins

from ..enchanting import (
    BASE_PLACEHOLDER,
    EnchantingError,
    eligible_bases,
    generated_fields,
    generated_name,
    get_or_create_generated_item,
)
from ..models import Enchantment, Item
from ..picker import record_pick, search_items
from ..values import format_item_value

BASES_LIMIT = 30


@method_decorator(admin_or_gm_required, name="dispatch")
class PickerSearchView(ClubScopedMixin, PermissionMixin, View):
    """HTMX endpoint for item picker search results."""

    def get(self, request, club_slug):
        membership = request.membership
        query = request.GET.get("q", "").strip()
        include_retired = request.GET.get("retired") == "1"
        multi = request.GET.get("multi") == "1"

        items = search_items(
            club=request.club,
            membership=membership,
            query=query,
            include_retired=include_retired,
        )

        # Prefetch tags to avoid N+1 in template
        items = items.prefetch_related("tags")

        # Format values for each item
        for item in items:
            item.display_value = format_item_value(item)

        context = {
            "items": items,
            "query": query,
            "include_retired": include_retired,
            "multi": multi,
            "ask_admin": not is_club_admin(request.user, request.club),
        }
        return render(request, "items/_picker_results.html", context)


def _enchantment_json(enchantment):
    return {
        "pk": enchantment.pk,
        "name_pattern": enchantment.name_pattern,
        "label": enchantment.name_pattern.replace(BASE_PLACEHOLDER, "…"),
        "rarity": enchantment.rarity,
        "rarity_label": enchantment.get_rarity_display(),
        "flat_cp": enchantment.flat_cp,
        "flat_display": format_coins(enchantment.flat_cp) if enchantment.flat_cp else "",
        "choice_label": enchantment.choice_label,
        "choices": list(enchantment.choices or []),
        "description": enchantment.description,
    }


@method_decorator(admin_or_gm_required, name="dispatch")
class EnchantmentListView(ClubScopedMixin, PermissionMixin, View):
    """GET JSON list of the club's active enchantments for the enchanted picker."""

    def get(self, request, club_slug):
        qs = Enchantment.objects.for_club(request.club).filter(retired=False)
        rarity = request.GET.get("rarity", "").strip()
        if rarity:
            qs = qs.filter(rarity=rarity)
        if request.GET.get("starting") == "1":
            qs = qs.filter(no_starting_equipment=False)
        enchantments = [_enchantment_json(e) for e in qs]
        return JsonResponse({"enchantments": enchantments})


@method_decorator(admin_or_gm_required, name="dispatch")
class EnchantmentBasesView(ClubScopedMixin, PermissionMixin, View):
    """GET JSON list of eligible base items for one enchantment."""

    def get(self, request, club_slug, pk):
        enchantment = self.get_club_object_or_404(
            Enchantment,
            queryset=Enchantment.objects.for_club(request.club).filter(retired=False),
            pk=pk,
        )
        bases = eligible_bases(request.club, enchantment)
        query = request.GET.get("q", "").strip()
        if query:
            bases = bases.filter(name__icontains=query)
        if request.GET.get("starting") == "1":
            bases = bases.filter(no_starting_equipment=False)
        bases = bases.order_by("name")[:BASES_LIMIT]

        payload = []
        for base in bases:
            fields = generated_fields(base, enchantment)
            preview_item = SimpleNamespace(
                value_cp=fields["value_cp"],
                is_stacked=fields["is_stacked"],
                unit_name=fields["unit_name"],
                value_units=fields["value_units"],
            )
            payload.append(
                {
                    "pk": base.pk,
                    "name": base.name,
                    "symbol": base.symbol,
                    "name_preview": generated_name(base, enchantment),
                    "value": format_item_value(preview_item),
                    "rarity_label": enchantment.get_rarity_display(),
                }
            )
        return JsonResponse({"bases": payload})


@method_decorator(admin_or_gm_required, name="dispatch")
class EnchantmentResolveView(ClubScopedMixin, PermissionMixin, View):
    """POST: create (or fetch) the generated item and return it like a normal pick."""

    def post(self, request, club_slug, pk):
        enchantment = self.get_club_object_or_404(
            Enchantment, queryset=Enchantment.objects.for_club(request.club), pk=pk
        )
        try:
            base_pk = int(request.POST.get("base", ""))
        except (TypeError, ValueError):
            return JsonResponse({"error": "Pick a base item first."}, status=422)
        base = self.get_club_object_or_404(Item, pk=base_pk)
        choice = request.POST.get("choice", "").strip()
        starting = request.POST.get("starting") == "1" or request.GET.get("starting") == "1"

        try:
            if starting and (enchantment.no_starting_equipment or base.no_starting_equipment):
                raise EnchantingError(
                    f"{generated_name(base, enchantment, choice)} "
                    "is not allowed as starting equipment."
                )
            item = get_or_create_generated_item(
                base, enchantment, choice=choice, actor=request.user
            )
        except EnchantingError as exc:
            return JsonResponse({"error": str(exc)}, status=422)
        except LimitReached as exc:
            return JsonResponse({"error": exc.message}, status=422)

        # Record the pick like a normal pick so it sorts first in later searches.
        if request.membership is not None:
            record_pick(request.membership, item)

        return JsonResponse(
            {
                "pk": item.pk,
                "name": item.name,
                "value": format_item_value(item),
                "symbol": item.symbol,
                "rarity_label": item.get_rarity_display(),
            }
        )

"""Filter and sort the item list. Shared by the index page and the sheet slices."""

from dataclasses import dataclass
from urllib.parse import urlencode

from django.db.models import F, Q, QuerySet
from django.db.models.fields import FloatField
from django.db.models.functions import Cast

from accounts.permissions import can_see_gm_details
from accounts.scoping import club_queryset

from .magic_types import MagicType
from .models import Item, ItemTag
from .picker import search_items


@dataclass(frozen=True)
class ItemListFilter:
    items: QuerySet
    q: str
    magic_type: str
    no_weight: bool
    tag_ids: list
    show_retired: bool
    weight_sort: str
    filter_parts: list
    path: str

    @classmethod
    def from_request(cls, request, is_admin):
        show_retired = is_admin and request.GET.get("retired") == "1"
        no_weight = request.GET.get("no_weight") == "1"
        q = request.GET.get("q", "").strip()[:200]
        weight_sort = request.GET.get("weight", "")

        items = club_queryset(request, Item)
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
                # AND filter: item must have ALL selected tags
                for tid in valid_tag_ids:
                    items = items.filter(tags=tid)
        if weight_sort == "asc":
            items = items.annotate(
                per_unit=Cast("weight_hundredth_lb", FloatField()) / F("weight_units")
            ).order_by(F("per_unit").asc(nulls_last=True), "name", "pk")
        elif weight_sort == "desc":
            items = items.annotate(
                per_unit=Cast("weight_hundredth_lb", FloatField()) / F("weight_units")
            ).order_by(F("per_unit").desc(nulls_last=True), "name", "pk")
        else:
            items = items.order_by("name", "pk")
        items = items.prefetch_related("tags")

        filter_parts = []
        if magic_type:
            filter_parts.append(("magic_type", magic_type))
        if no_weight:
            filter_parts.append(("no_weight", "1"))
        for tid in valid_tag_ids:
            filter_parts.append(("tag", str(tid)))
        if q:
            filter_parts.append(("q", q))

        return cls(
            items=items,
            q=q,
            magic_type=magic_type,
            no_weight=no_weight,
            tag_ids=valid_tag_ids,
            show_retired=show_retired,
            weight_sort=weight_sort,
            filter_parts=filter_parts,
            path=request.path,
        )

    def _sort_url(self, sort_val):
        """Sort links keep the filter parts and the retired state."""
        parts = list(self.filter_parts)
        if self.show_retired:
            parts.append(("retired", "1"))
        if sort_val:
            parts.append(("weight", sort_val))
        return "?" + urlencode(parts) if parts else ""

    @property
    def weight_off_url(self):
        return self._sort_url("")

    @property
    def weight_asc_url(self):
        return self._sort_url("asc")

    @property
    def weight_desc_url(self):
        return self._sort_url("desc")

    @property
    def retired_qs(self):
        """Filter parts only; the template adds retired=1."""
        return "&" + urlencode(self.filter_parts) if self.filter_parts else ""

    @property
    def hide_retired_qs(self):
        return "?" + urlencode(self.filter_parts) if self.filter_parts else ""

    @property
    def clear_url(self):
        return self.path + ("?retired=1" if self.show_retired else "")

    @property
    def active_filter_count(self):
        return (1 if self.magic_type else 0) + (1 if self.no_weight else 0) + len(self.tag_ids)

    def querystring(self):
        """Filter, retired and sort state as a query string, or an empty string."""
        parts = list(self.filter_parts)
        if self.show_retired:
            parts.append(("retired", "1"))
        if self.weight_sort:
            parts.append(("weight", self.weight_sort))
        return "?" + urlencode(parts) if parts else ""

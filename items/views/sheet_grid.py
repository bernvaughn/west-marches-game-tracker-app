"""Item catalogue grid: edit value, weight, rarity and tags of one page at once."""

from urllib.parse import urlencode

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.permissions import club_admin_required, is_club_admin
from items import armor
from items.listing import ItemListFilter
from items.magic_types import NONE_LABEL, MagicType
from items.models import ItemTag
from items.rarity import GROUPS
from items.sheet_grid import (
    GRID_PAGE_SIZE,
    error_summary,
    grid_rows,
    rows_from_post,
    save_grid,
)


def header_link(request, filters):
    """Return {"url", "label", "icon"?} for the admin header, or None."""
    if not is_club_admin(request.user, request.club):
        return None
    parts = list(filters.filter_parts)
    if filters.show_retired:
        parts.append(("retired", "1"))
    query = "?" + urlencode(parts) if parts else ""
    url = reverse("items:sheet_grid", args=[request.club.slug]) + query
    return {"url": url, "label": "Edit as grid", "icon": "table"}


@club_admin_required
def sheet_grid(request, club_slug):
    club = request.club
    filters = ItemListFilter.from_request(request, True)
    page_obj = Paginator(filters.items, GRID_PAGE_SIZE).get_page(request.GET.get("page"))
    posted = result = None
    if request.method == "POST":
        try:
            posted = rows_from_post(request.POST)
        except ValueError:
            return HttpResponseBadRequest("The grid form is incomplete.")
        result = save_grid(club, posted)
        if result.ok:
            if result.saved:
                noun = "item" if result.saved == 1 else "items"
                messages.success(request, f"Saved {result.saved} {noun}.")
            else:
                messages.info(request, "No changes to save.")
            return redirect(request.get_full_path())
    rows = grid_rows(list(page_obj.object_list), posted, result)
    summary = error_summary(rows)
    return render(
        request,
        "items/sheet/grid.html",
        {
            "rows": rows,
            "summary": summary,
            "failed": result is not None,
            "has_conflict": any(row["conflict"] for row in rows),
            "filters": filters,
            "q": filters.q,
            "magic_type": filters.magic_type,
            "magic_types": [("none", NONE_LABEL), *MagicType.choices],
            "no_weight": filters.no_weight,
            "show_retired": filters.show_retired,
            "selected_tag_ids": filters.tag_ids,
            "tag_options": ItemTag.objects.filter(club=club, retired=False).order_by("name"),
            "rarity_groups": GROUPS,
            "dex_rules": armor.DEX_RULES,
            "page_obj": page_obj,
            "page_range": list(
                page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=2, on_ends=1)
            ),
            "back_url": reverse("items:index", args=[club.slug]) + filters.querystring(),
        },
    )

"""Bulk actions on the items list (club admin only)."""

from django.contrib import messages
from django.db import transaction
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.htmx import htmx_or_redirect, render_modal_or_page
from accounts.permissions import club_admin_required
from downtime.models import AdventureChoice
from items.models import Item
from items.views.tags import _bulk_ids, _bulk_redirect, _count_text

PREVIEW_NAMES = 10


def _next_url(request):
    return _bulk_redirect(request).url


@club_admin_required
@require_POST
def bulk_retire(request, club_slug=None):
    """Retire the ticked items. Without confirm=1 it shows a confirm first."""
    ids, error = _bulk_ids(request)
    if error:
        messages.error(request, error)
        return htmx_or_redirect(request, _next_url(request))
    items = list(Item.objects.filter(club=request.club, pk__in=ids).order_by("name"))
    already = [i for i in items if i.retired]
    candidates = [i for i in items if not i.retired]
    gated_ids = set(
        AdventureChoice.objects.filter(
            gate_kind=AdventureChoice.GateKind.ITEM, gate_item__in=candidates
        ).values_list("gate_item_id", flat=True)
    )
    to_retire = [i for i in candidates if i.pk not in gated_ids]
    if request.POST.get("confirm") != "1":
        ctx = {
            "club": request.club,
            "names": [i.name for i in to_retire[:PREVIEW_NAMES]],
            "more": max(len(to_retire) - PREVIEW_NAMES, 0),
            "count": len(to_retire),
            "already": len(already),
            "gated": len(gated_ids),
            "ids": [i.pk for i in to_retire],
            "confirm_url": reverse("items:bulk_retire", args=[request.club.slug]),
            "next": _next_url(request),
            "page_title": f"Retire {_count_text(len(to_retire))}?",
        }
        return render_modal_or_page(
            request,
            "items/_bulk_retire_confirm.html",
            "items/bulk_retire_confirm.html",
            ctx,
        )
    with transaction.atomic():
        for item in to_retire:
            item.retired = True
            item.save(update_fields=["retired"])
    parts = [f"Retired {_count_text(len(to_retire))}."]
    if already:
        parts.append(f"{len(already)} were already retired.")
    if gated_ids:
        parts.append(f"{len(gated_ids)} skipped: they gate an adventure choice.")
    messages.success(request, " ".join(parts))
    return htmx_or_redirect(request, _next_url(request))

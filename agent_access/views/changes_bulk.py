"""Views for bulk approve of proposed changes."""

from django.shortcuts import render
from django.views.decorators.http import require_POST

from accounts.permissions import club_admin_required
from accounts.scoping import club_queryset

from ..models import ProposedChange
from ..services.bulk import BULK_APPROVE_LIMIT
from .changes import _kind_label


@club_admin_required
@require_POST
def change_bulk_confirm(request, club_slug):
    """Confirm which ticked changes will be bulk approved."""
    raw_ids = request.POST.getlist("change_ids")
    seen = set()
    ids = []
    for v in raw_ids:
        try:
            pk = int(v)
        except (TypeError, ValueError):
            continue
        if pk not in seen:
            seen.add(pk)
            ids.append(pk)

    if len(ids) > BULK_APPROVE_LIMIT:
        return render(
            request,
            "agent_access/changes/_bulk_confirm.html",
            {"too_many": True, "count": len(ids), "limit": BULK_APPROVE_LIMIT},
            status=200,
        )

    eligible_qs = (
        club_queryset(request, ProposedChange)
        .filter(pk__in=ids, parent__isnull=True, status="pending")
        .order_by("-created", "-pk")
    )
    eligible = list(eligible_qs)
    skipped = len(ids) - len(eligible)

    if not eligible:
        return render(
            request,
            "agent_access/changes/_bulk_confirm.html",
            {
                "rows": [],
                "count": 0,
                "skipped": skipped,
                "too_many": False,
                "limit": BULK_APPROVE_LIMIT,
            },
            status=200,
        )

    rows = []
    for change in eligible:
        payload = change.effective_payload or {}
        name = payload.get("name") or payload.get("new_name") or change.kind_label
        rows.append({"kind_label": _kind_label(change), "name": name, "pk": change.pk})

    return render(
        request,
        "agent_access/changes/_bulk_confirm.html",
        {
            "rows": rows,
            "count": len(rows),
            "skipped": skipped,
            "too_many": False,
            "limit": BULK_APPROVE_LIMIT,
        },
        status=200,
    )


@club_admin_required
@require_POST
def change_bulk_approve(request, club_slug):
    """Approve the ticked changes in bulk. Stub: 501."""
    from django.http import HttpResponse

    return HttpResponse(status=501)

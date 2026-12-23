"""Views for bulk approve of proposed changes."""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.permissions import club_admin_required
from accounts.scoping import club_queryset

from ..models import ProposedChange
from ..services.bulk import (
    BULK_APPROVE_LIMIT,
    SESSION_KEY,
    BulkLimitExceeded,
    bulk_approve,
    bulk_reject,
    row_label,
)


@club_admin_required
@require_POST
def change_bulk_confirm(request, club_slug):
    """Confirm which ticked changes will be bulk approved."""
    action = "reject" if request.POST.get("action") == "reject" else "approve"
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
            {
                "too_many": True,
                "count": len(ids),
                "limit": BULK_APPROVE_LIMIT,
                "action": action,
            },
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
                "action": action,
            },
            status=200,
        )

    rows = []
    for change in eligible:
        kind_label, name = row_label(change)
        rows.append({"kind_label": kind_label, "name": name, "pk": change.pk})

    return render(
        request,
        "agent_access/changes/_bulk_confirm.html",
        {
            "rows": rows,
            "count": len(rows),
            "skipped": skipped,
            "too_many": False,
            "limit": BULK_APPROVE_LIMIT,
            "action": action,
        },
        status=200,
    )


@club_admin_required
@require_POST
def change_bulk_approve(request, club_slug):
    """Approve the ticked changes in bulk."""
    ids = request.POST.getlist("change_ids")

    if not ids:
        messages.info(request, "Tick at least one proposal.")
        return redirect("agent_access:changes", club_slug=club_slug)

    try:
        result = bulk_approve(request.club, ids, request.user)
    except BulkLimitExceeded as exc:
        messages.error(
            request,
            (
                f"You ticked {exc.count} proposals. "
                f"Approve at most {exc.limit} at a time. "
                "None were approved."
            ),
        )
        return redirect("agent_access:changes", club_slug=club_slug)

    request.session[SESSION_KEY] = result.to_session()
    return redirect("agent_access:changes", club_slug=club_slug)


@club_admin_required
@require_POST
def change_bulk_reject(request, club_slug):
    """Reject the ticked changes in bulk with one shared reason."""
    ids = request.POST.getlist("change_ids")

    if not ids:
        messages.info(request, "Tick at least one proposal.")
        return redirect("agent_access:changes", club_slug=club_slug)

    reason = request.POST.get("reason", "")
    try:
        result = bulk_reject(request.club, ids, request.user, reason=reason)
    except BulkLimitExceeded as exc:
        messages.error(
            request,
            (
                f"You ticked {exc.count} proposals. "
                f"Reject at most {exc.limit} at a time. "
                "None were rejected."
            ),
        )
        return redirect("agent_access:changes", club_slug=club_slug)

    request.session[SESSION_KEY] = result.to_session()
    return redirect("agent_access:changes", club_slug=club_slug)

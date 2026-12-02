"""Views for reviewing and deciding proposed changes."""

import json

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.permissions import club_admin_required
from accounts.scoping import club_get_object_or_404, club_queryset

from ..change_kinds import ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable
from ..change_kinds import get as get_kind
from ..models import ProposedChange
from ..services.changes import approve, reject, undo

FILTERS = ["pending", "approved", "rejected", "reversed", "all"]


@club_admin_required
def change_list(request, club_slug):
    status = request.GET.get("status", "pending")
    if status not in FILTERS:
        status = "pending"
    qs = club_queryset(request, ProposedChange).select_related("connection")
    if status != "all":
        qs = qs.filter(status=status)
    changes = qs.order_by("-created", "-pk")
    return render(
        request,
        "agent_access/changes/list.html",
        {"changes": changes, "status": status, "filters": FILTERS},
    )


@club_admin_required
def change_detail(request, club_slug, pk):
    change = club_get_object_or_404(request, ProposedChange, pk=pk)
    try:
        kind = get_kind(change.kind)
        kind_label = kind.label
        rows = kind.diff(change)
        payload_json = None
    except ChangeInvalid:
        kind_label = change.kind
        rows = None
        payload_json = json.dumps(change.payload, indent=2)
    return render(
        request,
        "agent_access/changes/detail.html",
        {
            "change": change,
            "kind_label": kind_label,
            "rows": rows,
            "payload_json": payload_json,
        },
    )


@club_admin_required
@require_POST
def change_approve(request, club_slug, pk):
    change = club_get_object_or_404(request, ProposedChange, pk=pk)
    try:
        approve(change, request.user)
        messages.success(request, "Proposal approved.")
    except ChangeNotApplicable:
        change.refresh_from_db()
        messages.info(request, f"This proposal is already {change.status}.")
    except (ChangeInvalid, ChangeNotUndoable, NotImplementedError) as exc:
        messages.error(request, str(exc))
    return redirect("agent_access:change_detail", club_slug=club_slug, pk=pk)


@club_admin_required
@require_POST
def change_reject(request, club_slug, pk):
    change = club_get_object_or_404(request, ProposedChange, pk=pk)
    try:
        reject(change, request.user)
        messages.success(request, "Proposal rejected.")
    except ChangeNotApplicable:
        change.refresh_from_db()
        messages.info(request, f"This proposal is already {change.status}.")
    except (ChangeInvalid, ChangeNotUndoable, NotImplementedError) as exc:
        messages.error(request, str(exc))
    return redirect("agent_access:change_detail", club_slug=club_slug, pk=pk)


@club_admin_required
@require_POST
def change_undo(request, club_slug, pk):
    change = club_get_object_or_404(request, ProposedChange, pk=pk)
    try:
        undo(change, request.user)
        messages.success(request, "Proposal undone.")
    except ChangeNotApplicable:
        change.refresh_from_db()
        messages.info(request, f"This proposal is already {change.status}.")
    except ChangeNotUndoable as exc:
        messages.error(request, str(exc))
    except (ChangeInvalid, NotImplementedError) as exc:
        messages.error(request, str(exc))
    return redirect("agent_access:change_detail", club_slug=club_slug, pk=pk)

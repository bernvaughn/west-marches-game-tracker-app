"""Downtime point requests (D4). Mirrors the map requests queue (M12)."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import path

from accounts.apps import is_gm_or_admin
from accounts.permissions import club_member_required
from accounts.request_flow import (
    RequestFlowError,
    create_approve_decline_views,
    queue_queryset,
)
from accounts.scoping import club_get_object_or_404, club_queryset
from downtime import services
from downtime.forms_requests import PointRequestForm
from downtime.models import DowntimePointRequest
from player_characters.selection import own_characters, selected_character
from player_items.notices import decision_text

# Status choices for DowntimePointRequest
Status = type('Status', (), {'PENDING': 'pending', 'APPROVED': 'approved', 'DECLINED': 'declined'})


@club_member_required
def queue(request, club_slug):
    is_editor = is_gm_or_admin(request)
    qs = club_queryset(request, DowntimePointRequest)
    if not is_editor:
        qs = qs.filter(requested_by=request.membership) if request.membership else qs.none()
    qs = qs.select_related("requested_by__user", "decided_by__user").prefetch_related("characters")
    qs = queue_queryset(qs, Status.PENDING)
    return render(
        request,
        "downtime/requests/queue.html",
        {"club": request.club, "is_editor": is_editor, "requests": list(qs)},
    )


@club_member_required
def request_new(request, club_slug):
    if request.membership is None:
        raise PermissionDenied
    chars = own_characters(request)
    if request.method == "POST":
        form = PointRequestForm(request.POST, characters_qs=chars)
        if form.is_valid():
            d = form.cleaned_data
            with transaction.atomic():
                for char in d["characters"]:
                    req = DowntimePointRequest.objects.create(
                        club=request.club,
                        requested_by=request.membership,
                        points=d["points"],
                        note=d["note"],
                    )
                    req.characters.add(char)
            messages.success(request, "Point request sent.")
            return redirect("downtime:requests", club_slug=club_slug)
    else:
        wanted = request.GET.get("character", "")
        pick = chars.filter(pk=wanted).first() if wanted.isdigit() else None
        sel = pick or selected_character(request)
        form = PointRequestForm(
            characters_qs=chars, initial={"characters": [sel.pk]} if sel else {}
        )
    return render(
        request,
        "downtime/requests/form.html",
        {"club": request.club, "form": form, "has_characters": chars.exists()},
    )


def _get_object(request, pk):
    return club_get_object_or_404(request, DowntimePointRequest, pk=pk)


def _can_approve(req, chars):
    return len(chars) > 0


def _on_approve(req, chars, request):
    try:
        services.award(
            chars,
            req.points,
            note=req.note or "Point request",
            by=request.user,
            kind="request",
            source=f"request:{req.pk}",
            club=request.club,
        )
    except services.DowntimeError as exc:
        raise RequestFlowError(str(exc)) from exc


def _notice_text(req, chars, status, decision_note):
    char_names = [c.name for c in chars]
    subject = f"{req.points} downtime point{'s' if req.points != 1 else ''}"
    return decision_text(subject, char_names, status, decision_note)


approve, decline = create_approve_decline_views(
    model=DowntimePointRequest,
    open_status=Status.PENDING,
    approved_status=Status.APPROVED,
    declined_status=Status.DECLINED,
    get_object=_get_object,
    can_approve=_can_approve,
    cannot_approve_message="This request has no characters. Decline it instead.",
    on_approve=_on_approve,
    notice_text=_notice_text,
    redirect_name="downtime:requests",
)

requests_urls = [
    path("requests/", queue, name="requests"),
    path("requests/new/", request_new, name="request_new"),
    path("requests/<int:pk>/approve/", approve, name="request_approve"),
    path("requests/<int:pk>/decline/", decline, name="request_decline"),
]

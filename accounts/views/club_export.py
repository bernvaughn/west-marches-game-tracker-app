"""Ask for and download a full club export (owner or site admin)."""

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods

from core import club_export as builder
from core.models import ClubExport
from play_sessions.core import club_day

from .club_archive import _owner_or_site_admin


@_owner_or_site_admin
@require_http_methods(["GET", "POST"])
def club_export(request, club_slug):
    if request.method == "POST":
        try:
            builder.request_export(request.club, request.user)
        except builder.ExportBusy:
            messages.error(request, "An export is already waiting or running.")
        else:
            messages.success(request, "Your export is on its way. It can take a few minutes.")
        return redirect("accounts:club_export", club_slug=request.club.slug)
    now = timezone.now()
    exports = list(ClubExport.objects.filter(club=request.club).defer("content")[:20])
    busy = False
    for export in exports:
        export.is_live = (
            export.status == ClubExport.Status.READY
            and export.expires_at is not None
            and export.expires_at > now
        )
        export.is_expired = export.status == ClubExport.Status.EXPIRED or (
            export.status == ClubExport.Status.READY and not export.is_live
        )
        if export.status in (ClubExport.Status.PENDING, ClubExport.Status.RUNNING):
            busy = True
    return render(
        request,
        "accounts/clubs/export.html",
        {"exports": exports, "busy": busy, "keep_days": builder.KEEP_FOR.days},
    )


@_owner_or_site_admin
@require_GET
def club_export_download(request, club_slug, pk):
    export = get_object_or_404(
        ClubExport,
        pk=pk,
        club=request.club,
        status=ClubExport.Status.READY,
        expires_at__gt=timezone.now(),
        content__isnull=False,
    )
    day = club_day(request.club, export.finished_at or export.created)
    response = HttpResponse(bytes(export.content), content_type="application/zip")
    response["Content-Disposition"] = (
        f'attachment; filename="{request.club.slug}-export-{day.isoformat()}.zip"'
    )
    response["Cache-Control"] = "private, no-store"
    return response

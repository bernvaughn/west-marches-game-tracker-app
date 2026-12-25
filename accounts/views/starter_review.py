"""The "Look over your starter content" page for club admins."""

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from .. import starter_review
from ..permissions import club_admin_required


def _piece_or_404(request, kind, pk):
    piece = starter_review.get_piece(request.club, kind, pk)
    if piece is None:
        raise Http404
    return piece


@club_admin_required
def review(request, club_slug):
    return render(
        request,
        "accounts/starter_review/review.html",
        {"club": request.club, "rows": starter_review.starter_rows(request.club)},
    )


@club_admin_required
@require_POST
def keep(request, club_slug, kind, pk):
    piece = _piece_or_404(request, kind, pk)
    starter_review.keep(piece)
    messages.success(request, "Kept. The Starter mark is gone.")
    return redirect("accounts:starter_review", club_slug=request.club.slug)


@club_admin_required
@require_http_methods(["GET", "POST"])
def delete(request, club_slug, kind, pk):
    if kind == "shop":
        raise Http404
    piece = _piece_or_404(request, kind, pk)
    back = redirect("accounts:starter_review", club_slug=request.club.slug)
    if request.method == "POST":
        count = starter_review.map_location_count(piece) if kind == "map" else 0
        error = starter_review.delete(piece)
        if error:
            messages.error(request, error)
        elif count:
            phrase = starter_review.location_phrase(count)
            messages.success(request, f"Deleted. Its {phrase} are gone too.")
        else:
            messages.success(request, "Deleted.")
        return back
    row = next(
        (
            r
            for r in starter_review.starter_rows(request.club)
            if r["kind"] == kind and r["pk"] == pk
        ),
        {},
    )
    return render(
        request,
        "accounts/starter_review/confirm_delete.html",
        {
            "club": request.club,
            "kind": kind,
            "pk": pk,
            "name": row.get("name", ""),
            "note": row.get("note", ""),
        },
    )

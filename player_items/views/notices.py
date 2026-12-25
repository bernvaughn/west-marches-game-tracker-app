"""Views for player notices (U163)."""

from django.http import (
    HttpResponse,
    HttpResponseForbidden,
    HttpResponseNotAllowed,
    HttpResponseNotFound,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from accounts.htmx import is_htmx
from accounts.permissions import club_member_required
from core.redirects import safe_next_url
from player_characters.models import Character

from ..models import PlayerNotice
from ..notices import sheet_notices_context


@club_member_required
def dismiss_notice(request, club_slug, pk):
    """POST: dismiss a PlayerNotice owned by the current membership.

    Only the notice's own membership may dismiss it. HTMX requests get an
    empty 200 so the calling page can swap the notice row out; other
    requests redirect to the dashboard.
    """
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    notice = get_object_or_404(PlayerNotice.objects.for_club(request.club), pk=pk)
    if notice.membership_id != request.membership.id:
        return HttpResponseForbidden("You can only dismiss your own notices.")

    notice.dismiss()

    if is_htmx(request):
        return HttpResponse("")
    return redirect(reverse("accounts:player_dashboard", args=[request.club.slug]))


@club_member_required
def dismiss_all_notices(request, club_slug):
    """POST: dismiss all the member's open notices, or one character's.

    With a ``character`` id the character must be the member's own (else 404)
    and only notices of that character go. Without one, every open notice of
    the member goes. HTMX gets the block again, rendered with what is left.
    """
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    notices = PlayerNotice.objects.for_club(request.club).filter(
        membership=request.membership, dismissed_at__isnull=True
    )
    character = None
    character_id = request.POST.get("character", "")
    if character_id:
        if not character_id.isdigit():
            return HttpResponseNotFound()
        character = get_object_or_404(
            Character.objects.filter(club=request.club, owner=request.membership),
            pk=int(character_id),
        )
        notices = notices.filter(character=character)
    notices.update(dismissed_at=timezone.now())

    if is_htmx(request):
        if character is not None:
            context = sheet_notices_context(request, character)
            if not context["notices"]:
                return HttpResponse("")
            context["club"] = request.club
            return render(request, "player_items/_notices.html", context)
        return render(
            request,
            "accounts/_dashboard_notices.html",
            {"provider_context": {"notices": []}, "club": request.club},
        )
    target = safe_next_url(request, request.POST.get("next"))
    return redirect(target or reverse("accounts:player_dashboard", args=[request.club.slug]))

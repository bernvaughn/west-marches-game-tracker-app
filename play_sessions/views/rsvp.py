"""Views for RSVP (P13: per player)."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.htmx import hx_response, is_htmx, set_hx_headers
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from core.redirects import safe_next_url

from .. import core
from ..hooks_attendance import _who_is_coming_context
from ..hooks_calendar import _next_session_ctx
from ..hooks_rsvp import _rsvp_section_context
from ..models import PlayerRSVP, PlaySession
from ..rsvp_awards import pay_due_rsvp_points
from ..rsvp_forms import RsvpForm, rsvp_refusal


@club_member_required
@require_POST
def rsvp_set(request, club_slug, pk):
    """Set or update an RSVP for a session.

    POST parameters:
        answer: "yes", "maybe", or "no"
        member: (optional) membership pk; managers can answer for any member
        next: (optional) redirect URL after success

    Returns:
        - HTMX: re-renders the RSVP section fragment (swap #rsvp-section outerHTML),
          or the dashboard card wrapper when HX-Target is coming-up-rsvp-<pk>
        - Regular: redirects to next (if safe) or session detail
    """
    session = club_get_object_or_404(request, PlaySession, pk=pk)

    membership = getattr(request, "membership", None)
    # Superusers may not have a membership in the club but can still manage RSVPs
    if membership is None and not request.user.is_superuser:
        return HttpResponseBadRequest("No membership found for this club.")

    # Validate form
    form = RsvpForm(request.POST, club=session.club)
    if not form.is_valid():
        return HttpResponseBadRequest(
            "Your RSVP did not save. Reload the page and pick your answer again."
        )

    answer = form.cleaned_data["answer"]
    target_member = form.cleaned_data.get("member") or membership

    # Check refusal rules
    refusal = rsvp_refusal(request, session, target_member)
    if refusal:
        raise PermissionDenied(refusal)

    # Save RSVP
    PlayerRSVP.objects.update_or_create(
        session=session,
        member=target_member,
        defaults={"answer": answer, "answered_by": request.user, "answered_at": timezone.now()},
    )

    paid = pay_due_rsvp_points(session.club).get(target_member.pk)
    saved = "Your RSVP has been saved."
    if paid and target_member == membership:
        saved = f"Your RSVP is saved. You got {paid} downtime {'point' if paid == 1 else 'points'}."

    # Success handling
    next_url = safe_next_url(request, form.cleaned_data.get("next"))

    if is_htmx(request):
        # `next` only drives non-HTMX redirects. The dashboard card names its
        # own wrapper as the target; every other HTMX post gets the section.
        trigger = {
            "toast": {"message": saved, "type": "success"},
            "rsvpChanged": True,
        }
        confirm = request.POST.get("confirm") == "1"
        card_id = f"coming-up-rsvp-{session.pk}"
        if request.headers.get("HX-Target") == card_id:
            ctx = _next_session_ctx(request, session.club, membership)
            row = next((r for r in ctx["coming_up"] if r["id"] == session.pk), None)
            if row is None or not row.get("can_rsvp"):
                fallback = next_url or reverse(
                    "play_sessions:session_detail", args=[club_slug, session.pk]
                )
                return hx_response(redirect=fallback, trigger=trigger)
            html = render_to_string(
                "play_sessions/_coming_up_rsvp.html",
                {
                    "session": row,
                    "club": session.club,
                    "rsvp_next": ctx["rsvp_next"],
                    "confirm": confirm,
                    "saved_answer": PlayerRSVP.Answer(answer).label if confirm else None,
                },
                request=request,
            )
        else:
            context = _rsvp_section_context(request, session)
            html = render_to_string("play_sessions/_rsvp_section.html", context, request=request)
            if not core.can_manage_sessions(request.user, session.club):
                html += render_to_string(
                    "play_sessions/_who_is_coming.html",
                    {
                        "session": session,
                        "club": session.club,
                        **_who_is_coming_context(request, session),
                        "oob": True,
                    },
                    request=request,
                )
        return set_hx_headers(HttpResponse(html), trigger=trigger)

    # Use a toast when the redirect has an anchor so the confirmation
    # stays in view after the browser jumps to the card.
    if next_url and "#" in next_url:
        messages.success(request, saved, extra_tags="toast-success")
    else:
        messages.success(request, saved)
    if next_url:
        return redirect(next_url)
    return redirect("play_sessions:session_detail", club_slug=club_slug, pk=session.pk)

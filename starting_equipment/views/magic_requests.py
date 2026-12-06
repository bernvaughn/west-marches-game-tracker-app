"""Views for magic starting item requests (admin decision)."""

from django.contrib import messages as flash
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts.htmx import hx_response, is_htmx, render_modal_or_page
from accounts.models import Message
from accounts.permissions import club_admin_required
from accounts.scoping import club_get_object_or_404
from items.models import Item
from ledger.models import LedgerLine
from ledger.services import record as ledger_record
from player_characters.models import Character
from starting_equipment.magic import (
    ItemNotPickable,
    StaleDecision,
    decide_request,
)
from starting_equipment.models import MagicItemRequest, MagicStartingSlot


@club_admin_required
@require_GET
def magic_request_decide_confirm(request, club_slug, pk, decision):
    """
    GET: Render the confirm modal for approving or declining a magic
    item request. The confirm form POSTs to magic_request_decide.
    """
    if decision not in ("approve", "decline"):
        raise Http404

    magic_request = club_get_object_or_404(
        request,
        MagicItemRequest,
        pk=pk,
    )
    magic_request = MagicItemRequest.objects.select_related("character", "slot", "slot__character").get(
        pk=magic_request.pk
    )

    action = "Approve" if decision == "approve" else "Decline"
    confirm_url = reverse(
        "starting_equipment:magic_request_decide",
        kwargs={"club_slug": club_slug, "pk": pk, "decision": decision},
    )

    # For approve, the "Continue" link goes to the item create form with magic_request parameter
    item_create_url = None
    if decision == "approve":
        item_create_url = reverse("items:create", args=[club_slug]) + f"?magic_request={pk}"

    return render_modal_or_page(
        request,
        "starting_equipment/magic/_decide_confirm.html",
        "starting_equipment/magic/decide_confirm.html",
        {
            "magic_request": magic_request,
            "decision": decision,
            "action": action,
            "confirm_url": confirm_url,
            "item_create_url": item_create_url,
        },
    )


@club_admin_required
@require_POST
def magic_request_decide(request, club_slug, pk, decision):
    """
    POST: Handle the decline decision for a magic item request.
    Approve is handled via the item create form (which calls decide_request with the item).
    """
    if decision not in ("approve", "decline"):
        raise Http404

    magic_request = club_get_object_or_404(
        request,
        MagicItemRequest,
        pk=pk,
    )
    magic_request = MagicItemRequest.objects.select_related("character", "slot", "slot__character").get(
        pk=magic_request.pk
    )

    if decision == "approve":
        # Approve should go through the item create form, not directly here
        return HttpResponseBadRequest("Approve must go through the item create form")

    # Handle decline
    decision_note = request.POST.get("decision_note", "").strip()

    try:
        decide_request(magic_request, request.user, approve=False, note=decision_note)
    except ValueError as e:
        return HttpResponseBadRequest(str(e))
    except StaleDecision:
        if is_htmx(request):
            return hx_response(
                trigger={
                    "toast": {"message": "This request has already been decided.", "type": "error"}
                }
            )
        flash.error(request, "This request has already been decided.")
        return redirect("accounts:message_inbox", club_slug=club_slug)

    if is_htmx(request):
        return hx_response(trigger={"appModalClose": True, "inboxChanged": True})

    flash.success(request, "Request declined.")
    return redirect("accounts:message_inbox", club_slug=club_slug)

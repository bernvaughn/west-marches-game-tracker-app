"""Views for starting equipment magic item requests (legacy decide/status)."""

from django.contrib import messages as flash
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts.htmx import hx_response, is_htmx, render_modal_or_page
from accounts.models import Message
from accounts.permissions import admin_or_gm_required, club_member_required
from accounts.scoping import club_get_object_or_404
from ledger.models import LedgerLine
from ledger.services import record as ledger_record
from player_characters.models import Character
from starting_equipment.models import (
    StartingEquipmentRequest,
    StartingEquipmentTemplate,
)


@club_member_required
@require_GET
def request_status(request, club_slug, pk):
    """
    HTMX partial rendering a single request's status row for character sheet.
    """
    starting_request = club_get_object_or_404(
        request,
        StartingEquipmentRequest,
        pk=pk,
    )
    # Apply select_related after club scoping
    starting_request = StartingEquipmentRequest.objects.select_related("item", "decided_by").get(
        pk=starting_request.pk
    )

    # Check permission: same as character detail view
    character = starting_request.character
    membership = request.membership
    can_view = (
        membership.is_club_admin or membership.is_game_master or character.owner_id == membership.id
    )
    if not can_view:
        raise Http404

    return render(
        request,
        "starting_equipment/requests/_status_row.html",
        {"request": starting_request},
    )


@admin_or_gm_required
@require_POST
def request_decide(request, club_slug, pk, decision):
    """
    Admin/GM approve or decline a starting equipment request.
    """
    starting_request = club_get_object_or_404(
        request,
        StartingEquipmentRequest,
        pk=pk,
    )
    # Apply select_related after club scoping
    starting_request = StartingEquipmentRequest.objects.select_related("character", "item").get(
        pk=starting_request.pk
    )

    if decision not in ("approve", "decline"):
        raise Http404

    if decision == "approve":
        # Set request to APPROVED
        starting_request.status = StartingEquipmentRequest.Status.APPROVED
        starting_request.decided_by = request.user
        starting_request.decided_at = timezone.now()
        starting_request.save(update_fields=["status", "decided_by", "decided_at"])

        # Grant item via ledger - single ledger line for this item only
        ledger_record(
            character=starting_request.character,
            kind="award",
            lines=[
                LedgerLine(
                    item=starting_request.item,
                    quantity=starting_request.quantity,
                    coins=0,
                )
            ],
            note=f"Starting equipment: {starting_request.item.name}",
            actor=request.user,
        )
    else:
        # Decline
        decision_note = request.POST.get("decision_note", "").strip()
        starting_request.status = StartingEquipmentRequest.Status.DECLINED
        starting_request.decided_by = request.user
        starting_request.decided_at = timezone.now()
        starting_request.decision_note = decision_note
        starting_request.save(update_fields=["status", "decided_by", "decided_at", "decision_note"])

    # Mark the linked inbox message handled
    if starting_request.message_id:
        starting_request.message.status = Message.Status.HANDLED
        starting_request.message.save(update_fields=["status"])

    if is_htmx(request):
        return hx_response(trigger={"appModalClose": True, "inboxChanged": True})

    flash.success(request, f"Request {decision}d.")
    return redirect("accounts:message_inbox", club_slug=club_slug)


@admin_or_gm_required
@require_GET
def request_decide_confirm(request, club_slug, pk, decision):
    """
    GET: Render the confirm modal for approving or declining a starting
    equipment request. The confirm form POSTs to request_decide.
    """
    if decision not in ("approve", "decline"):
        raise Http404

    starting_request = club_get_object_or_404(
        request,
        StartingEquipmentRequest,
        pk=pk,
    )

    action = "Approve" if decision == "approve" else "Decline"
    confirm_url = reverse(
        "starting_equipment:request_decide",
        kwargs={"club_slug": club_slug, "pk": pk, "decision": decision},
    )

    return render_modal_or_page(
        request,
        "starting_equipment/requests/_decide_confirm.html",
        "starting_equipment/requests/decide_confirm.html",
        {
            "starting_request": starting_request,
            "decision": decision,
            "action": action,
            "confirm_url": confirm_url,
        },
    )

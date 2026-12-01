"""Shared request approve/decline flow for downtime and map requests.

This module encapsulates the common queue ordering and decision transaction
pattern used by both DowntimePointRequest (D4) and MapRequest (M12).
"""

from django.contrib import messages
from django.db import transaction
from django.db.models import Case, IntegerField, When
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import admin_or_gm_required
from player_items.notices import notify_decision

__all__ = [
    "queue_queryset",
    "RequestFlowError",
    "decide",
    "create_approve_decline_views",
]


def queue_queryset(qs, open_status):
    """Annotate queryset with open_first and order by (open_first, -created).

    Args:
        qs: A queryset of a request model (DowntimePointRequest or MapRequest).
        open_status: The status value that represents an "open" request
            (e.g., DowntimePointRequest.Status.PENDING or MapRequest.Status.REQUESTED).

    Returns:
        Queryset annotated with open_first (0 for open, 1 otherwise) and ordered.
    """
    return qs.annotate(
        open_first=Case(
            When(status=open_status, then=0),
            default=1,
            output_field=IntegerField(),
        )
    ).order_by("open_first", "-created")


class RequestFlowError(Exception):
    """Raised by an approve callback to abort the decision with a user message.

    The message will be shown to the user and the transaction will be rolled back.
    """

    def __init__(self, message):
        super().__init__(message)
        self.user_message = message


def decide(
    request,
    club_slug,
    pk,
    status,
    *,
    model,
    open_status,
    approved_status,
    get_object,
    can_approve,
    cannot_approve_message,
    on_approve,
    notice_text,
    redirect_name,
):
    """Execute the shared decide transaction pattern.

    Flow:
    1. Get club-scoped object via get_object.
    2. In transaction.atomic():
       - Check can_approve precondition only when approving.
       - Claim the request (update status from open_status to status).
       - If not claimed (already decided): info message + redirect.
       - If approved: call on_approve; on RequestFlowError -> rollback + error + redirect.
       - Build notice text and call notify_decision.
    3. Success message + redirect.

    Args:
        request: The HTTP request.
        club_slug: The club slug for redirect.
        pk: Primary key of the request.
        status: Target status (approved or declined).
        model: The request model class (for the claim update).
        open_status: The status value representing an open request.
        approved_status: The status value representing approved.
        get_object: Callable(request, pk) -> request instance (club-scoped).
        can_approve: Callable(request_obj, characters) -> bool.
        cannot_approve_message: Error message when can_approve returns False.
        on_approve: Callable(request_obj, characters, request) -> None.
            Called inside transaction when status == approved_status.
            May raise RequestFlowError to abort with a user message.
        notice_text: Callable(request_obj, characters, status, decision_note) -> str.
            Builds the notification text.
        redirect_name: URL name for redirect (e.g., "downtime:requests").

    Returns:
        Redirect response.
    """
    req = get_object(request, pk)

    with transaction.atomic():
        characters = list(req.characters.all())

        # Precondition check only when approving
        if status == approved_status and not can_approve(req, characters):
            messages.error(request, cannot_approve_message)
            return redirect(redirect_name, club_slug=club_slug)

        # Claim: atomically update from open_status to target status
        claimed = model.objects.filter(pk=pk, status=open_status).update(
            status=status, decided_by=request.membership, decided_at=timezone.now()
        )
        if not claimed:
            messages.info(request, "This request was already decided.")
            return redirect(redirect_name, club_slug=club_slug)

        # Approved path: run the app-specific approval logic
        if status == approved_status:
            try:
                on_approve(req, characters, request)
            except RequestFlowError as exc:
                transaction.set_rollback(True)
                messages.error(request, exc.user_message)
                return redirect(redirect_name, club_slug=club_slug)

        # Build notice and notify
        decision_note = request.POST.get("decision_note", "").strip()
        text = notice_text(req, characters, status, decision_note)
        character = characters[0] if len(characters) == 1 else None
        notify_decision(req.requested_by, character, text)

    messages.success(request, f"Request {status}.")
    return redirect(redirect_name, club_slug=club_slug)


def create_approve_decline_views(
    *,
    model,
    open_status,
    approved_status,
    declined_status,
    get_object,
    can_approve,
    cannot_approve_message,
    on_approve,
    notice_text,
    redirect_name,
):
    """Factory creating approve and decline views.

    Returns a tuple (approve_view, decline_view), each decorated with
    @admin_or_gm_required and @require_POST.

    Args:
        model: The request model class.
        open_status: The status value representing an open request.
        approved_status: The status value representing approved.
        declined_status: The status value representing declined.
        get_object: Callable(request, pk) -> request instance.
        can_approve: Callable(request_obj, characters) -> bool.
        cannot_approve_message: Error message when can_approve returns False.
        on_approve: Callable(request_obj, characters, request) -> None.
        notice_text: Callable(request_obj, characters, status, decision_note) -> str.
        redirect_name: URL name for redirect.

    Returns:
        (approve_view, decline_view)
    """

    @admin_or_gm_required
    @require_POST
    def approve(request, club_slug, pk):
        return decide(
            request,
            club_slug,
            pk,
            approved_status,
            model=model,
            open_status=open_status,
            approved_status=approved_status,
            get_object=get_object,
            can_approve=can_approve,
            cannot_approve_message=cannot_approve_message,
            on_approve=on_approve,
            notice_text=notice_text,
            redirect_name=redirect_name,
        )

    @admin_or_gm_required
    @require_POST
    def decline(request, club_slug, pk):
        return decide(
            request,
            club_slug,
            pk,
            declined_status,
            model=model,
            open_status=open_status,
            approved_status=approved_status,
            get_object=get_object,
            can_approve=can_approve,
            cannot_approve_message=cannot_approve_message,
            on_approve=on_approve,
            notice_text=notice_text,
            redirect_name=redirect_name,
        )

    return approve, decline

"""Views for bulk approve of proposed changes."""

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from accounts.permissions import club_admin_required

from ..services.bulk import SESSION_KEY, BulkLimitExceeded, bulk_approve


@club_admin_required
@require_POST
def change_bulk_confirm(request, club_slug):
    """Confirm which ticked changes will be bulk approved. Stub: 501."""
    return HttpResponse(status=501)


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

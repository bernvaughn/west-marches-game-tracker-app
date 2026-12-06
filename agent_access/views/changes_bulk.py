"""Stub views for bulk approve of proposed changes.

Both views return HTTP 501 until S2 implements them. Nothing else calls them
yet.
"""

from django.http import HttpResponse
from django.views.decorators.http import require_POST

from accounts.permissions import club_admin_required


@club_admin_required
@require_POST
def change_bulk_confirm(request, club_slug):
    """Confirm which ticked changes will be bulk approved. Stub: 501."""
    return HttpResponse(status=501)


@club_admin_required
@require_POST
def change_bulk_approve(request, club_slug):
    """Approve the ticked changes in bulk. Stub: 501."""
    return HttpResponse(status=501)

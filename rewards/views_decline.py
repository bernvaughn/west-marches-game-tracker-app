from django.http import Http404

from accounts.permissions import admin_or_gm_required


@admin_or_gm_required
def decline(request, club_slug, pk):
    """Stub. Slice G2 declines a request with a note."""
    raise Http404

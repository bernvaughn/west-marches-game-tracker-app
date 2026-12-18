from django.http import Http404
from django.views.decorators.http import require_POST

from accounts.permissions import admin_or_gm_required


@admin_or_gm_required
def grant(request, club_slug, pk):
    """Stub. Slice G1 builds the grant sheet."""
    raise Http404


@admin_or_gm_required
@require_POST
def grant_undo(request, club_slug, pk):
    """Stub. Slice G1 undoes a grant."""
    raise Http404

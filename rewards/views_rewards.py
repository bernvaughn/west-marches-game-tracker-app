from django.http import Http404
from django.views.decorators.http import require_POST

from accounts.permissions import club_member_required


@club_member_required
def character_rewards(request, club_slug, pk):
    """Stub. Slice P1 builds the character rewards page."""
    raise Http404


@club_member_required
@require_POST
def mark_nothing(request, club_slug, pk, session_pk):
    """Stub. Slice P2 records "nothing to record" marks."""
    raise Http404


@club_member_required
@require_POST
def outside_dismiss(request, club_slug, pk):
    """Stub. Slice P2 hides the outside rewards prompt."""
    raise Http404

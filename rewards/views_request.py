from django.http import Http404

from accounts.permissions import club_member_required


@club_member_required
def request_new(request, club_slug, pk):
    """Stub. Slice N1 builds the reward request form."""
    raise Http404

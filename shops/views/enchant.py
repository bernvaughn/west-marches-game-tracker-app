from django.http import Http404

from accounts.permissions import club_member_required


@club_member_required
def enchant(request, club_slug, shop_id, line_id):
    raise Http404

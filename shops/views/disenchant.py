from django.http import Http404

from accounts.permissions import club_member_required


@club_member_required
def remove_enchantment(request, club_slug, shop_id, item_id):
    raise Http404

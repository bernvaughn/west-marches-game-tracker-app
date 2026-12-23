"""Record that a club admin has looked at the shop (first-steps step 3)."""

from django.utils import timezone

from accounts.models import Club


def mark_shop_checked(request):
    club = request.club
    membership = getattr(request, "membership", None)
    if club.shop_checked_at is not None or membership is None or not membership.is_club_admin:
        return
    now = timezone.now()
    Club.objects.filter(pk=club.pk, shop_checked_at__isnull=True).update(shop_checked_at=now)
    club.shop_checked_at = now

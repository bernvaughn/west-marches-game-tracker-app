from django import template
from django.utils import timezone

from .. import transfers
from ..models import ClubTransfer
from ..plan_limits import plan_for_user

register = template.Library()


@register.inclusion_tag("accounts/clubs/_transfer_offers.html", takes_context=True)
def club_transfer_offers(context):
    user = context["request"].user
    if not user.is_authenticated:
        return {"offers": []}
    rows = ClubTransfer.objects.filter(
        to_owner=user,
        status=ClubTransfer.Status.PENDING,
        expires_at__gte=timezone.now(),
        club__isnull=False,
    ).select_related("club", "from_owner")
    plan = plan_for_user(user)
    offers = [{"transfer": t, "over": transfers.over_limits(t.club, plan)} for t in rows]
    return {"offers": offers, "request": context["request"]}

"""Dismiss a notice on the club home (first-steps card, time zone notice)."""

from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.redirects import safe_next_url

from ..models import Membership
from ..permissions import club_admin_required

NOTICE_FIELDS = {
    "timezone": "timezone_notice_done_at",
    "first_steps": "first_steps_dismissed_at",
}


@require_POST
@club_admin_required
def dismiss(request, club_slug, notice):
    field = NOTICE_FIELDS.get(notice)
    if field is None:
        raise Http404
    if request.membership is None:
        raise PermissionDenied
    Membership.objects.filter(pk=request.membership.pk, **{f"{field}__isnull": True}).update(
        **{field: timezone.now()}
    )
    target = safe_next_url(request, request.POST.get("next"))
    if target:
        return redirect(target)
    return redirect("club_home", club_slug=club_slug)

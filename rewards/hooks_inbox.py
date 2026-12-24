"""Review inbox source for open reward requests. It routes each request to the table's GM."""

from django.db.models import Exists, OuterRef, Q
from django.template.loader import render_to_string
from django.urls import reverse

from accounts.models import Message
from accounts.review_inbox import (
    ALREADY_DECIDED,
    NOT_FOUND,
    OPEN_PAGE,
    InboxDecisionError,
    InboxItem,
)
from play_sessions.models import SessionAttendance

from . import notices
from .models import RewardRequest

KEY = "reward_requests"


def _is_admin(request):
    member = getattr(request, "membership", None)
    return bool(request.user.is_superuser or (member and member.is_club_admin))


def _can_see_any(request):
    if getattr(request, "club", None) is None:
        return False
    member = getattr(request, "membership", None)
    return bool(_is_admin(request) or (member and member.is_game_master))


def visible_requests(request):
    """Open requests the viewer answers. Mirrors `can_finalize_table` for a seat's table."""
    qs = RewardRequest.objects.filter(club=request.club, message__status=Message.Status.OPEN)
    if not _can_see_any(request):
        return qs.none()
    if _is_admin(request):
        return qs
    user = request.user
    seat = SessionAttendance.objects.filter(
        session=OuterRef("session_id"), character=OuterRef("character_id"), played=True
    ).filter(
        Q(table__isnull=True)
        | Q(table__is_default=True)
        | Q(table__gm=user, table__gm_is_guest=False)
        | (Q(table__gm_is_guest=True) & ~Q(table__gm=user))
    )
    return qs.filter(Q(session__isnull=True) | Exists(seat))


def _loaded(qs):
    return qs.select_related("message__sender__user", "character", "session__club")


def back_url(request):
    """Where a GM who is not a club admin goes back to. Admins keep the message inbox."""
    if _is_admin(request):
        return None
    return reverse("accounts:review_inbox", args=[request.club.slug]) + f"?source={KEY}"


def _who(req):
    user = req.message.sender.user
    return f"{user.display_name or user.email} ({req.character.name})"


def _pk(item_key):
    try:
        return int(item_key)
    except (TypeError, ValueError):
        raise InboxDecisionError(NOT_FOUND) from None


class RewardRequestSource:
    key = KEY
    label = "Reward requests"

    def visible(self, request):
        return _can_see_any(request)

    def items(self, request):
        return [
            InboxItem(
                source=self.key,
                item_key=str(req.pk),
                title="Rewards from " + notices.session_label(req),
                who=_who(req),
                created=req.message.created,
                open_url=reverse("rewards:grant", args=[request.club.slug, req.pk]),
                quick_approve=False,
                quick_reject=False,
            )
            for req in _loaded(visible_requests(request)).order_by("message__created", "pk")
        ]

    def preview(self, request, item_key):
        req = _loaded(visible_requests(request)).filter(pk=_pk(item_key)).first()
        if req is None:
            raise InboxDecisionError(NOT_FOUND)
        context = {
            "msg": req.message,
            "title": "Rewards from " + notices.session_label(req),
            "who": _who(req),
            "needs_grant": True,
        }
        return render_to_string(
            "accounts/review_inbox/_message_preview.html", context, request=request
        )

    def decide(self, request, item_key, action, reason):
        req = (
            RewardRequest.objects.filter(
                pk__in=visible_requests(request).filter(pk=_pk(item_key)).values("pk")
            )
            .select_related("message")
            .first()
        )
        if req is None:
            raise InboxDecisionError(NOT_FOUND)
        if req.message.status != Message.Status.OPEN:
            raise InboxDecisionError(ALREADY_DECIDED)
        raise InboxDecisionError(OPEN_PAGE)


SOURCE = RewardRequestSource()

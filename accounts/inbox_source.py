"""Review inbox source for open club messages (U575)."""

from __future__ import annotations

from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.text import Truncator

from .messages import set_reply
from .models import Message
from .permissions import is_club_admin
from .review_inbox import (
    ALREADY_DECIDED,
    NOT_FOUND,
    OPEN_PAGE,
    InboxDecisionError,
    InboxItem,
)

# Their decision lives in starting_equipment, which also settles the request.
GRANT_KINDS = {
    Message.Kind.STARTING_REQUEST,
    Message.Kind.MAGIC_ITEM_REQUEST,
    Message.Kind.REWARD_REQUEST,
}


def _title(msg):
    for line in msg.body.splitlines():
        if line.strip():
            return Truncator(line.strip()).chars(60)
    return msg.get_kind_display()


def _who(msg):
    user = msg.sender.user
    who = user.display_name or user.email
    if msg.character:
        who += f" ({msg.character.name})"
    return who


def _pk(item_key):
    try:
        return int(item_key)
    except (TypeError, ValueError):
        raise InboxDecisionError(NOT_FOUND) from None


class MessageInboxSource:
    key = "messages"
    label = "Messages"

    def visible(self, request):
        club = getattr(request, "club", None)
        return club is not None and is_club_admin(request.user, club)

    def _open_url(self, request, msg):
        slug = request.club.slug
        if msg.kind == Message.Kind.REWARD_REQUEST:
            return reverse("rewards:grant", args=[slug, msg.reward_request.pk])
        if msg.kind in GRANT_KINDS:
            return reverse("accounts:message_inbox", args=[slug]) + f"?status=open&kind={msg.kind}"
        return reverse("accounts:message_detail", args=[slug, msg.pk])

    def items(self, request):
        qs = (
            Message.objects.for_club(request.club)
            .filter(status=Message.Status.OPEN)
            .exclude(kind=Message.Kind.REWARD_REQUEST)
            .select_related("sender__user", "character", "reward_request")
            .order_by("created", "pk")
        )
        return [
            InboxItem(
                source=self.key,
                item_key=str(msg.pk),
                title=_title(msg),
                who=_who(msg),
                created=msg.created,
                open_url=self._open_url(request, msg),
                quick_approve=msg.kind not in GRANT_KINDS,
                quick_reject=msg.kind not in GRANT_KINDS,
                approve_label="Mark handled",
                reject_label="Close",
                reason_label="Reply to the player (optional)",
                reason_on_approve=True,
            )
            for msg in qs
        ]

    def preview(self, request, item_key):
        pk = _pk(item_key)
        msg = (
            Message.objects.for_club(request.club)
            .select_related("sender__user", "character")
            .filter(pk=pk)
            .first()
        )
        if msg is None:
            raise InboxDecisionError(NOT_FOUND)
        context = {
            "msg": msg,
            "title": _title(msg),
            "who": _who(msg),
            "needs_grant": msg.kind in GRANT_KINDS,
        }
        return render_to_string(
            "accounts/review_inbox/_message_preview.html", context, request=request
        )

    def decide(self, request, item_key, action, reason):
        """Approve marks Handled, reject marks Closed. The reason is sent as the reply."""
        pk = _pk(item_key)
        msg = Message.objects.for_club(request.club).select_for_update().filter(pk=pk).first()
        if msg is None:
            raise InboxDecisionError(NOT_FOUND)
        if msg.status != Message.Status.OPEN:
            raise InboxDecisionError(ALREADY_DECIDED)
        if msg.kind in GRANT_KINDS:
            raise InboxDecisionError(OPEN_PAGE)
        if action == "approve":
            msg.status = Message.Status.HANDLED
            text = "Marked handled."
        else:
            msg.status = Message.Status.CLOSED
            text = "Closed."
        msg.save(update_fields=["status"])
        if set_reply(msg, reason, request.user):
            text += " Reply sent."
        return text


SOURCE = MessageInboxSource()

"""Review inbox source for player item groups. Reject means "Leave as is"."""

import base64
import binascii
from urllib.parse import urlencode

from django.template.loader import render_to_string
from django.urls import reverse

from accounts import review_inbox
from accounts.permissions import is_club_admin
from accounts.review_inbox import InboxDecisionError, InboxItem

from .grouping import _canonical_name, group_by_name_key
from .models import PlayerItem
from .services import leave_group_as_is

OPEN = PlayerItem.Review.OPEN


def _encode_key(name_key):
    return base64.urlsafe_b64encode(name_key.encode()).decode().rstrip("=")


def _decode_key(item_key):
    try:
        padded = item_key + "=" * (-len(item_key) % 4)
        return base64.urlsafe_b64decode(padded.encode()).decode()
    except (binascii.Error, UnicodeError, ValueError):
        return None


def _who(open_items):
    names = sorted({i.character.name for i in open_items})
    text = ", ".join(names[:3])
    if len(names) > 3:
        text += f" and {len(names) - 3} more"
    return text


class PlayerItemSource:
    key = "player_items"
    label = "Player items"

    def visible(self, request):
        club = getattr(request, "club", None)
        return bool(club and is_club_admin(request.user, club))

    def items(self, request):
        qs = PlayerItem.objects.for_club(request.club).filter(review=OPEN)
        qs = qs.select_related("character").order_by("created")
        url = reverse("player_items:review", args=[request.club.slug])
        out = []
        for name_key, rows in _by_key(qs).items():
            name = _canonical_name(name_key)
            out.append(
                InboxItem(
                    source=self.key,
                    item_key=_encode_key(name_key),
                    title=name,
                    who=_who(rows),
                    created=rows[0].created,
                    open_url=f"{url}?{urlencode({'q': name})}",
                    quick_approve=False,
                    quick_reject=True,
                )
            )
        return out

    def _name_key(self, item_key):
        name_key = _decode_key(item_key)
        if not name_key:
            raise InboxDecisionError(review_inbox.NOT_FOUND)
        return name_key

    def preview(self, request, item_key):
        name_key = self._name_key(item_key)
        rows = list(
            PlayerItem.objects.for_club(request.club)
            .filter(name_key=name_key)
            .select_related("character")
            .order_by("created")
        )
        if not any(r.review == OPEN for r in rows):
            raise InboxDecisionError(review_inbox.NOT_FOUND)
        group = group_by_name_key(rows)[0]
        return render_to_string(
            "player_items/_inbox_preview.html", {"group": group}, request=request
        )

    def decide(self, request, item_key, action, reason):
        if action != "reject":
            raise InboxDecisionError(review_inbox.OPEN_PAGE)
        name_key = self._name_key(item_key)
        if not PlayerItem.objects.for_club(request.club).filter(name_key=name_key).exists():
            raise InboxDecisionError(review_inbox.NOT_FOUND)
        if not leave_group_as_is(request.club, name_key):
            raise InboxDecisionError(review_inbox.ALREADY_DECIDED)
        return "Player items left as is."


def _by_key(qs):
    groups = {}
    for item in qs:
        groups.setdefault(item.name_key, []).append(item)
    return groups


SOURCE = PlayerItemSource()

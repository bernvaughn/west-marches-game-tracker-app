"""Review inbox source for custom species, classes and backgrounds.

Each item is one unit that `pending_total` counts: a pending group or an option that
still needs features. Linking, adding and keeping need more than yes or no.
"""

import base64
import binascii

from django.template.loader import render_to_string
from django.urls import reverse

from accounts import review_inbox
from accounts.permissions import is_club_admin
from accounts.review_inbox import InboxDecisionError, InboxItem

from . import custom_values as cv
from .kinds import KINDS
from .models import CustomValueReview


def _encode(text):
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def _decode(text):
    try:
        padded = text + "=" * (-len(text) % 4)
        return base64.urlsafe_b64decode(padded.encode()).decode()
    except (binascii.Error, UnicodeError, ValueError):
        return None


def _who(characters):
    names = sorted({c.name for c in characters})
    text = ", ".join(names[:3])
    if len(names) > 3:
        text += f" and {len(names) - 3} more"
    return text


class CustomValueSource:
    key = "custom_values"
    label = "Custom values"

    def visible(self, request):
        club = getattr(request, "club", None)
        return bool(club and is_club_admin(request.user, club))

    def items(self, request):
        club = request.club
        url = reverse("character_options:custom_values", args=[club.slug])
        out = []
        for group in cv.pending_groups(club):
            kind = KINDS[group["kind"]]
            out.append(
                InboxItem(
                    source=self.key,
                    item_key=f"g-{group['kind']}-{_encode(group['key'])}",
                    title=f"{kind.singular}: {group['display']}",
                    who=_who(group["characters"]),
                    created=min(c.created for c in group["characters"]),
                    open_url=url,
                    quick_approve=False,
                    quick_reject=False,
                )
            )
        for row in cv.options_needing_features(club):
            kind = KINDS[row["kind"]]
            option = row["option"]
            out.append(
                InboxItem(
                    source=self.key,
                    item_key=f"f-{row['kind']}-{option.pk}",
                    title=f"Add features: {kind.singular} {option.name}",
                    who="",
                    created=self._added_at(club, row["kind"], option),
                    open_url=url,
                    quick_approve=False,
                    quick_reject=False,
                )
            )
        return out

    @staticmethod
    def _added_at(club, kind_slug, option):
        field = cv._REVIEW_FK[kind_slug]
        review = (
            CustomValueReview.objects.for_club(club)
            .filter(outcome=CustomValueReview.Outcome.ADDED, **{field: option})
            .order_by("created")
            .first()
        )
        return review.created

    def _find(self, request, item_key):
        club = request.club
        prefix, _, rest = item_key.partition("-")
        kind_slug, _, tail = rest.partition("-")
        if prefix not in ("g", "f") or kind_slug not in KINDS or not tail:
            raise InboxDecisionError(review_inbox.NOT_FOUND)
        if prefix == "g":
            key = _decode(tail)
            for group in cv.pending_groups(club, kind_slug):
                if group["key"] == key:
                    return {"group": group, "kind": KINDS[kind_slug]}
        else:
            for row in cv.options_needing_features(club):
                if row["kind"] == kind_slug and str(row["option"].pk) == tail:
                    return {"option": row["option"], "kind": KINDS[kind_slug]}
        raise InboxDecisionError(review_inbox.NOT_FOUND)

    def preview(self, request, item_key):
        context = self._find(request, item_key)
        return render_to_string("character_options/_inbox_preview.html", context, request=request)

    def decide(self, request, item_key, action, reason):
        raise InboxDecisionError(review_inbox.OPEN_PAGE)


SOURCE = CustomValueSource()

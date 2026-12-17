"""Review inbox source for downtime point requests. It reuses the queue's decision flow."""

from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.urls import reverse

from accounts import request_flow, review_inbox
from accounts.features import feature_enabled
from accounts.permissions import is_club_admin, is_game_master
from accounts.review_inbox import InboxDecisionError, InboxItem
from accounts.scoping import club_queryset

from .models import DowntimePointRequest
from .views.requests import FLOW

Status = DowntimePointRequest.Status


class DowntimePointSource:
    key = "downtime_point_requests"
    label = "Downtime point requests"

    def visible(self, request):
        club = getattr(request, "club", None)
        if not club or not feature_enabled(club, "downtime"):
            return False
        return bool(is_club_admin(request.user, club) or is_game_master(request.user, club))

    def items(self, request):
        qs = (
            club_queryset(request, DowntimePointRequest)
            .filter(status=Status.PENDING)
            .select_related("requested_by__user")
            .prefetch_related("characters")
            .order_by("created")
        )
        url = reverse("downtime:requests", args=[request.club.slug])
        items = []
        for req in qs:
            names = [c.name for c in req.characters.all()]
            unit = "point" if req.points == 1 else "points"
            title = f"{req.points} downtime {unit}"
            if names:
                title += " for " + ", ".join(names)
            items.append(
                InboxItem(
                    source=self.key,
                    item_key=str(req.pk),
                    title=title,
                    who=req.requested_by.user.display_name,
                    created=req.created,
                    open_url=url,
                    quick_approve=bool(names),
                    quick_reject=True,
                )
            )
        return items

    def _pk(self, item_key):
        try:
            return int(item_key)
        except (TypeError, ValueError):
            raise InboxDecisionError(review_inbox.NOT_FOUND) from None

    def preview(self, request, item_key):
        req = get_object_or_404(
            club_queryset(request, DowntimePointRequest).select_related("requested_by__user"),
            pk=self._pk(item_key),
        )
        ctx = {"req": req, "characters": list(req.characters.all())}
        return render_to_string("downtime/_inbox_preview.html", ctx, request=request)

    def decide(self, request, item_key, action, reason):
        status = Status.APPROVED if action == "approve" else Status.DECLINED
        try:
            request_flow.decide_request(
                request, self._pk(item_key), status, decision_note=reason, **FLOW
            )
        except request_flow.AlreadyDecided as exc:
            raise InboxDecisionError(review_inbox.ALREADY_DECIDED) from exc
        except request_flow.RequestFlowError as exc:
            raise InboxDecisionError(exc.user_message) from exc
        if action == "approve":
            return "Downtime point request approved."
        return "Downtime point request declined."


SOURCE = DowntimePointSource()

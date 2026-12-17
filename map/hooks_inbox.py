"""Review inbox source for map requests. It reuses the queue page's decision flow."""

from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.urls import reverse

from accounts import request_flow, review_inbox
from accounts.features import feature_enabled
from accounts.review_inbox import InboxDecisionError, InboxItem
from accounts.scoping import club_queryset

from .models import MapRequest
from .views.requests import FLOW, _can_approve, _location_label
from .visibility import is_map_editor

Status = MapRequest.Status


def _title(req):
    if req.kind == MapRequest.Kind.VISIT:
        name = req.map.name if req.map else "Map deleted"
        return f"Visit: {name} ({req.q}, {req.r})"
    place = req.location.name if req.location else "Location deleted"
    return f"{req.get_kind_display()}: {place}"


class MapRequestSource:
    key = "map_requests"
    label = "Map requests"

    def visible(self, request):
        club = getattr(request, "club", None)
        return bool(club and feature_enabled(club, "map") and is_map_editor(request.user, club))

    def items(self, request):
        qs = (
            club_queryset(request, MapRequest)
            .filter(status=Status.REQUESTED)
            .select_related("map", "location__tile", "tile", "requested_by__user")
            .prefetch_related("characters")
            .order_by("created")
        )
        url = reverse("map:requests", args=[request.club.slug])
        return [
            InboxItem(
                source=self.key,
                item_key=str(req.pk),
                title=_title(req),
                who=req.requested_by.user.display_name,
                created=req.created,
                open_url=url,
                quick_approve=_can_approve(req, list(req.characters.all())),
                quick_reject=True,
            )
            for req in qs
        ]

    def _pk(self, item_key):
        try:
            return int(item_key)
        except (TypeError, ValueError):
            raise InboxDecisionError(review_inbox.NOT_FOUND) from None

    def preview(self, request, item_key):
        req = get_object_or_404(
            club_queryset(request, MapRequest).select_related(
                "map", "location__tile", "tile", "requested_by__user"
            ),
            pk=self._pk(item_key),
        )
        characters = list(req.characters.all())
        ctx = {
            "req": req,
            "characters": characters,
            "location_label": _location_label(req.location, characters, True),
        }
        return render_to_string("map/_inbox_preview.html", ctx, request=request)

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
        return "Map request approved." if action == "approve" else "Map request declined."


SOURCE = MapRequestSource()

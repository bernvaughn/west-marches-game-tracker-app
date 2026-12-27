"""Rests on a play copy: one POST writes one change row, so Undo takes it back."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.permissions import club_member_required

from . import access, rests, services, views_track
from . import state as state_mod
from .models import PlayCopyChange as K
from .tracker import Tracker


def _number(request, name):
    try:
        return max(0, int(request.POST.get(name, "")))
    except ValueError:
        return 0


@club_member_required
@require_POST
def rest(request, club_slug, copy_pk):
    copy = access.get_copy_or_404(request, copy_pk)
    if not access.can_track(request.user, copy):
        raise PermissionDenied
    which = request.POST.get("rest", "")
    snapshot = copy.snapshot
    tracker = Tracker.from_snapshot(snapshot)
    if which == "short":
        dice = {
            b.key: n
            for b in tracker.boxes
            if b.kind == "hit_dice" and (n := _number(request, f"dice-{b.key}")) > 0
        }
        hp = min(_number(request, "hp"), rests.HP_GAIN_MAX)
        kind, text = K.Kind.SHORT_REST, rests.summary("short", dice=dice, hp_gained=hp)
        mutate = lambda s: rests.short_rest(s, snapshot, dice=dice, hp_gained=hp)  # noqa: E731
    elif which == "long":
        kind, text = K.Kind.LONG_REST, rests.summary("long")
        mutate = lambda s: rests.long_rest(s, snapshot)  # noqa: E731
    elif (
        which == "new_day"
        and rests.menu(tracker, state_mod.clean(copy.state, snapshot))["has_dawn"]
    ):
        kind, text = K.Kind.NEW_DAY, rests.summary("new_day")
        mutate = lambda s: rests.new_day(s, snapshot)  # noqa: E731
    else:
        return HttpResponseBadRequest("Unknown rest.")
    try:
        services.apply_change(
            copy,
            by=getattr(request, "membership", None),
            kind=kind,
            box_key="",
            summary=text,
            mutate=mutate,
        )
    except services.ReadOnlyCopy:
        raise PermissionDenied from None
    if request.headers.get("Accept", "").startswith("application/json"):
        return JsonResponse(views_track.payload(copy, views_track._announce(copy, text)))
    messages.success(request, text)
    url = reverse("play_tracker:play_copy", args=[club_slug, copy.pk])
    return redirect(f"{url}#pc-hp")

"""A read-only page that shows a club's use against its plan limits."""

from django.shortcuts import render
from django.views.decorators.http import require_GET

from config import plans

from ..permissions import REFUSAL_CLUB_ADMIN, _club_check, is_club_admin
from ..plan_limits import effective_plan, owned_club_count, usage
from .public import _FEATURE_ROWS

_ROW_LABELS = {
    "players": "Players",
    "characters": "Characters",
    "items": "Items",
    "town": "Town entries",
}
_ROW_NOTES = {
    "characters": "Characters of people who left count until you archive them.",
    "town": "Shops, downtime actions and quests.",
}

club_admin_or_owner_required = _club_check(
    lambda r: is_club_admin(r.user, r.club) or r.club.owner_id == r.user.pk,
    REFUSAL_CLUB_ADMIN,
)


def _row(key, label, used, limit, note=""):
    if limit is None:
        percent, state = 0, "ok"
    else:
        percent = min(100, round(used * 100 / limit)) if limit else 100
        state = "over" if used > limit else "full" if used == limit else "ok"
    return {
        "key": key,
        "label": label,
        "used": used,
        "used_text": f"{used:,}",
        "limit": limit,
        "limit_text": "" if limit is None else f"{limit:,}",
        "shown": used if limit is None else min(used, limit),
        "percent": percent,
        "state": state,
        "note": note,
    }


def plan_use_rows(club):
    plan = effective_plan(club)
    limits = plans.LIMITS[plan]
    used = usage(club)
    rows = []
    if club.owner_id is not None:
        rows.append(
            _row("clubs", "Clubs the owner has", owned_club_count(club.owner), limits["clubs"])
        )
    for key in plans.CLUB_RESOURCES:
        rows.append(_row(key, _ROW_LABELS[key], used[key], limits[key], _ROW_NOTES.get(key, "")))
    return rows


@club_admin_or_owner_required
@require_GET
def plan_use(request, club_slug):
    club = request.club
    plan = effective_plan(club)
    features = [(label, key in plans.FEATURES[plan]) for key, label in _FEATURE_ROWS]
    return render(
        request,
        "accounts/clubs/plan_use.html",
        {
            "club": club,
            "plan_name": plans.PLAN_NAMES[plan],
            "rows": plan_use_rows(club),
            "features": features,
        },
    )

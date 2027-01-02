from django.shortcuts import render

from accounts.permissions import admin_or_gm_required
from play_sessions.core import club_today

from .economy import (
    DEFAULT_WEEKS,
    RANGES,
    economy_advice,
    snapshot_dates,
    wealth_by_level,
    weekly_flows,
)


@admin_or_gm_required
def index(request, club_slug):
    try:
        weeks = int(request.GET.get("weeks", DEFAULT_WEEKS))
    except ValueError:
        weeks = DEFAULT_WEEKS
    if weeks not in RANGES:
        weeks = DEFAULT_WEEKS
    today = club_today(request.club)
    context = {
        "club": request.club,
        "flows": weekly_flows(request.club, weeks, today=today),
        "wealth": wealth_by_level(request.club, snapshot_dates(weeks, today)),
        "advice": economy_advice(request.club, today=today),
        "weeks": weeks,
        "ranges": RANGES,
    }
    return render(request, "ledger/economy.html", context)

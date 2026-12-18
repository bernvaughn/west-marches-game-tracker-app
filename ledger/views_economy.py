from django.shortcuts import render

from accounts.permissions import admin_or_gm_required

from .economy import DEFAULT_WEEKS, RANGES, weekly_flows


@admin_or_gm_required
def index(request, club_slug):
    try:
        weeks = int(request.GET.get("weeks", DEFAULT_WEEKS))
    except ValueError:
        weeks = DEFAULT_WEEKS
    if weeks not in RANGES:
        weeks = DEFAULT_WEEKS
    context = {
        "club": request.club,
        "flows": weekly_flows(request.club, weeks),
        "weeks": weeks,
        "ranges": RANGES,
    }
    return render(request, "ledger/economy.html", context)

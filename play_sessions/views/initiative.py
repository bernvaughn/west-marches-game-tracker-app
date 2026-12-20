"""Pick characters and send them to Improved Initiative."""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.csp import csp_override

from accounts.permissions import admin_or_gm_required
from accounts.scoping import club_get_object_or_404
from config.csp import csp_with

from .. import initiative
from ..models import PlaySession

LAUNCH_URL = "https://improvedinitiative.app/launchencounter/"
LAUNCH_ORIGIN = "https://improvedinitiative.app"


def _url(name, club, session):
    return reverse(f"play_sessions:{name}", kwargs={"club_slug": club.slug, "pk": session.pk})


@admin_or_gm_required
def initiative_picker(request, club_slug, pk):
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    club = request.club
    rows = initiative.picker_rows(club, session, numbers=request.method != "POST")
    valid = {r["character"].pk for r in rows}

    if request.method == "POST":
        submitted = set()
        for raw in request.POST.getlist("characters"):
            try:
                submitted.add(int(raw))
            except ValueError:
                continue
        action = request.POST.get("action")
        if action == "select_yes":
            submitted |= {r["character"].pk for r in rows if r["group"] == initiative.ROW_YES}
        # Keep list order so the send page matches the picker.
        picked = [r["character"].pk for r in rows if r["character"].pk in submitted & valid]
        initiative.save_pick(request, session, picked)
        if action == "next":
            if not picked:
                messages.error(request, "Tick at least one character.")
            else:
                return redirect(_url("initiative_send", club, session))
        return redirect(_url("initiative_picker", club, session))

    ticked = set(initiative.saved_pick(request, session)) & valid
    for row in rows:
        row["ticked"] = row["character"].pk in ticked
    groups = [
        ("Said Yes", [r for r in rows if r["group"] == initiative.ROW_YES]),
        ("Said Maybe", [r for r in rows if r["group"] == initiative.ROW_MAYBE]),
        ("Everyone else", [r for r in rows if r["group"] == initiative.ROW_OTHER]),
    ]
    return render(
        request,
        "play_sessions/initiative_picker.html",
        {
            "club": club,
            "session": session,
            "groups": [(label, rs) for label, rs in groups if rs],
            "count": len(ticked),
            "back_url": _url("session_detail", club, session),
        },
    )


@admin_or_gm_required
@csp_override(csp_with("form-action", LAUNCH_ORIGIN))
def initiative_send(request, club_slug, pk):
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    club = request.club
    rows = initiative.picker_rows(club, session)
    ticked = set(initiative.saved_pick(request, session))
    picked = [r for r in rows if r["character"].pk in ticked]
    if not picked:
        return redirect(_url("initiative_picker", club, session))
    return render(
        request,
        "play_sessions/initiative_send.html",
        {
            "club": club,
            "session": session,
            "rows": picked,
            "count": len(picked),
            "combatants_json": initiative.combatants_json(club, [r["character"] for r in picked]),
            "launch_url": LAUNCH_URL,
            "picker_url": _url("initiative_picker", club, session),
        },
    )

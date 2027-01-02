"""The table sheets picker and the print page for several characters."""

from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods

from accounts.permissions import club_member_required, is_club_admin, is_game_master
from accounts.scoping import club_queryset
from character_build.build import preload_builds
from play_sessions.core import club_today
from play_sessions.models import AttendanceHint, PlayerRSVP, PlaySession, SessionAttendance
from player_characters.models import Character
from player_characters.views.character_slips import slip_queryset

from . import printing
from .forms_table_sheets import TableSheetsForm
from .tracker import tracker_for

SESSION_KEY = "table_sheets_double_sided"
PICKER = "play_tracker/table_sheets.html"


def session_character_ids(session):
    """Ids of the characters at the table: those who played, else hints and "yes" RSVPs."""
    played = set(
        SessionAttendance.objects.filter(session=session, played=True).values_list(
            "character_id", flat=True
        )
    )
    if played:
        return played
    return likely_character_ids(session)


def likely_character_ids(session):
    """Ids of the characters with a hint or a "yes" RSVP, whether or not they played."""
    hinted = set(
        AttendanceHint.objects.filter(session=session).values_list("character_id", flat=True)
    )
    hinted_owners = set(Character.objects.filter(pk__in=hinted).values_list("owner_id", flat=True))
    yes_members = set(
        PlayerRSVP.objects.filter(session=session, answer=PlayerRSVP.Answer.YES).values_list(
            "member_id", flat=True
        )
    )
    open_members = yes_members - hinted_owners
    if open_members:
        hinted |= set(
            Character.objects.filter(club=session.club, owner_id__in=open_members).values_list(
                "pk", flat=True
            )
        )
    return hinted


def _session(request):
    raw = request.GET.get("session", "")
    if not raw.isdigit():
        return None
    return club_queryset(request, PlaySession).filter(pk=int(raw)).first()


@club_member_required
@require_GET
def table_sheets(request, club_slug):
    qs = slip_queryset(request)
    session = _session(request)
    ticked = session_character_ids(session) if session else set()
    rows = sorted(qs, key=lambda c: (c.pk not in ticked, c.name.lower()))
    return render(
        request,
        PICKER,
        {
            "form": TableSheetsForm(queryset=qs),
            "double_sided": bool(request.session.get(SESSION_KEY, False)),
            "characters": rows,
            "ticked": ticked,
            "session": session,
            "can_roster": is_club_admin(request.user, request.club)
            or is_game_master(request.user, request.club),
        },
    )


@club_member_required
@require_http_methods(["GET", "POST"])
def table_sheets_print(request, club_slug):
    qs = slip_queryset(request)
    form = TableSheetsForm(request.GET, queryset=qs)
    if not form.is_valid():
        if request.method == "POST":
            return HttpResponse(status=400)
        session = _session(request)
        return render(
            request,
            PICKER,
            {
                "form": form,
                "characters": qs,
                "ticked": set(),
                "session": session,
                "double_sided": form["double_sided"].value() in ("on", "true", "True", True),
            },
        )
    chosen = sorted(form.cleaned_data["characters"], key=lambda c: c.name.lower())
    if request.method == "POST":
        printing.mark_printed(*chosen)
        return HttpResponse(status=204)
    double_sided = form.cleaned_data["double_sided"]
    request.session[SESSION_KEY] = double_sided
    preload_builds(chosen)
    today = club_today(request.club)
    sheets = [printing.sheet_context(tracker_for(c), today, character=c) for c in chosen]
    session = _session(request)
    if session:
        back_url = reverse("play_sessions:session_detail", args=[request.club.slug, session.pk])
        back_label = "Back to session"
    else:
        back_url = reverse("play_tracker:table_sheets", args=[request.club.slug])
        back_label = "Back to table sheets"
    return render(
        request,
        "play_tracker/table_sheets_pages.html",
        {
            "sheets": sheets,
            "double_sided": double_sided,
            "back_url": back_url,
            "back_label": back_label,
        },
    )

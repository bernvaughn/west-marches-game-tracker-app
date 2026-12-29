"""One screen to seat every character of a session after the draw."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.cache import patch_vary_headers

from accounts.htmx import is_htmx, set_hx_headers
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404

from .. import core
from ..attendance_forms import SeatingForm
from ..models import PlaySession
from ..services_attendance import (
    SeatingError,
    all_on_one_note,
    attendance_history,
    save_session_seating,
    seating_rows,
)
from .attendance import add_members, forget_added, listed_maybe_ids


@club_member_required
def seating(request, club_slug, pk):
    """Tick who came and pick each character's table, then save once."""
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    club = request.club
    if not core.can_manage_sessions(request.user, club):
        raise PermissionDenied("Only a game master or club admin can seat the session.")
    if session.cancelled:
        raise Http404("This session is canceled.")
    layout = request.POST.get("layout") or "player"
    notice = ""
    level = messages.INFO

    def build_form(data=None):
        also = listed_maybe_ids(request, session)
        rows, open_tables = seating_rows(session, club, also_member_ids=also)
        form = SeatingForm(
            club, session, data, rows=rows, open_tables=open_tables, also_member_ids=also
        )
        return form, rows, also

    data = request.POST if request.method == "POST" else None
    # A page opened before the upgrade still has the single-member button.
    if data and data.get("add_member"):
        data = data.copy()
        data["add_members"] = data["add_member"]
        data["add"] = "1"
    form, rows, also = build_form(data)
    if form.is_bound:
        if not form.is_valid():
            error = next(iter(form.non_field_errors()), "Check the seating list and try again.")
            notice = str(error)
            level = messages.ERROR
        elif "add" in data or "add_all" in request.POST:
            members = (
                form.fields["add_members"].queryset
                if "add_all" in request.POST
                else form.cleaned_data["add_members"]
            )
            if members:
                picks = form.picks
                add_members(request, session, members)
                notice = f"Added {len(members)} to the list."
                level = messages.SUCCESS
                form, rows, also = build_form()
                form.picks = picks
            else:
                notice = "Pick at least one member."
        elif request.POST.get("switch") in ("player", "table"):
            layout = request.POST["switch"]
        else:
            seats = form.seats()
            try:
                save_session_seating(session, seats, request.user, also_member_ids=also)
            except SeatingError as error:
                messages.error(request, str(error))
            else:
                forget_added(request, session)
                message = "Seating saved."
                absent = list(seats.values()).count(None)
                if absent:
                    message += f" {absent} marked absent because they had no table."
                note = all_on_one_note(session)
                if note:
                    message += f" {note}"
                messages.success(request, message)
                return redirect("play_sessions:session_detail", club_slug=club.slug, pk=session.pk)

    for pk, cr in form.characters.items():
        if request.method == "POST":
            cr["checked"], cr["picked"] = form.picks.get(pk, (False, ""))
        else:
            cr["picked"] = str(cr["seat"].pk) if cr["seat"] else ""
    context = {
        "session": session,
        "club": club,
        "rows": rows,
        "form": form,
        "layout": layout,
        "tables": [(table, form.by_table[key]) for key, table in form.tables.items()],
        "locked": [cr for row in rows for cr in row["characters"] if cr["locked"]],
        "note": all_on_one_note(session) if request.method != "POST" else "",
        "history": attendance_history(session, club),
        "session_started": session.starts_at <= timezone.now(),
        "page_title": "Seat everyone",
    }
    if notice and not is_htmx(request):
        messages.add_message(request, level, notice)
    response = render(request, "play_sessions/seating.html", context)
    if notice and is_htmx(request):
        kind = {messages.ERROR: "danger", messages.SUCCESS: "success", messages.INFO: "info"}[level]
        set_hx_headers(response, trigger={"toast": {"message": notice, "type": kind}})
    patch_vary_headers(response, ["HX-Request"])
    return response

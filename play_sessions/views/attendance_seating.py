"""One screen to seat every character of a session after the draw."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone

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
from .attendance import add_member_from_post, forget_added, listed_maybe_ids


@club_member_required
def seating(request, club_slug, pk):
    """Tick who came and pick each character's table, then save once."""
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    club = request.club
    if not core.can_manage_sessions(request.user, club):
        raise PermissionDenied("Only a game master or club admin can seat the session.")
    if session.cancelled:
        raise Http404("This session is cancelled.")
    seating_url = request.path

    also = listed_maybe_ids(request, session)
    rows, open_tables = seating_rows(session, club, also_member_ids=also)
    if request.method == "POST":
        form = SeatingForm(club, session, request.POST, rows=rows, also_member_ids=also)
        if request.POST.get("add_member"):
            add_member_from_post(request, session, form, can_add=True)
            return redirect(seating_url)
        if form.is_valid():
            try:
                save_session_seating(session, form.seats(), request.user, also_member_ids=also)
            except SeatingError as error:
                messages.error(request, str(error))
            else:
                forget_added(request, session)
                message = "Seating saved."
                note = all_on_one_note(session)
                if note:
                    message += f" {note}"
                messages.success(request, message)
                return redirect("play_sessions:session_detail", club_slug=club.slug, pk=session.pk)
        else:
            for error in form.non_field_errors():
                messages.error(request, error)
            if not form.non_field_errors():
                messages.error(request, "The seating did not save. Check the list.")
        came = set(form.data.getlist("came"))
        chosen = {pk: form.data.get(f"table-{pk}") for pk in form.characters}
        for row in rows:
            for cr in row["characters"]:
                pk = cr["character"].pk
                if pk in form.characters:
                    cr["checked"] = str(pk) in came
                    cr["picked"] = chosen.get(pk)
    else:
        form = SeatingForm(club, session, rows=rows, also_member_ids=also)

    for row in rows:
        for cr in row["characters"]:
            if "picked" not in cr:
                cr["picked"] = str(cr["seat"].pk) if cr["seat"] else ""
    context = {
        "session": session,
        "club": club,
        "rows": rows,
        "form": form,
        "open_tables": open_tables,
        "note": all_on_one_note(session) if request.method != "POST" else "",
        "history": attendance_history(session, club),
        "session_started": session.starts_at <= timezone.now(),
        "page_title": "Seat everyone",
    }
    return render(request, "play_sessions/seating.html", context)

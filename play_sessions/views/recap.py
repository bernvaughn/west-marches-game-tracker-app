"""Views for the recap feature."""

from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.scoping import club_get_object_or_404

from .. import core, recap_forms, table_access
from ..models import PlaySession

NOTES_CONFLICT = (
    "Another GM changed these notes while you were editing. Their text is shown below. "
    "Add your change again, then save."
)


def _norm(text):
    return (text or "").replace("\r\n", "\n").strip()


@table_access.table_runner_required
def recap_edit(request, club_slug, pk):
    """Edit the recap of one table, and the GM notes for GMs and club admins.

    The table comes from ``?table=<pk>``. Guests edit only their own table.
    Sessions from another club give 404. The form carries the notes as they were
    when it loaded, so a stale copy never overwrites another GM's newer notes.
    """
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    table = request.table
    show_notes = core.can_manage_sessions(request.user, request.club)
    detail_url = reverse("play_sessions:session_detail", kwargs={"club_slug": club_slug, "pk": pk})
    saved_notes = None

    if request.method == "POST":
        form = recap_forms.TableRecapForm(request.POST, table=table, show_notes=show_notes)
        if form.is_valid():
            recap = form.cleaned_data["recap"]
            with transaction.atomic():
                session = PlaySession.objects.select_for_update().get(pk=session.pk)
                write_notes = False
                if show_notes:
                    seen = _norm(form.cleaned_data["gm_notes_seen"])
                    write_notes = _norm(form.cleaned_data["gm_notes"]) != seen
                    if write_notes and _norm(session.gm_notes) != seen:
                        saved_notes = session.gm_notes
                if saved_notes is None:
                    table.recap = recap
                    table.save(update_fields=["recap"])
                    fields = []
                    if table.is_default:
                        session.recap = recap
                        fields.append("recap")
                    if write_notes:
                        session.gm_notes = form.cleaned_data["gm_notes"]
                        fields.append("gm_notes")
                    if fields:
                        session.save(update_fields=[*fields, "updated"])
            if saved_notes is None:
                messages.success(
                    request, "Recap and notes saved." if show_notes else "Recap saved."
                )
                return redirect(f"{detail_url}#section-recap")
            data = request.POST.copy()
            data["gm_notes_seen"] = saved_notes
            form = recap_forms.TableRecapForm(data, table=table, show_notes=show_notes)
            form.is_valid()
            form.add_error("gm_notes", NOTES_CONFLICT)
    else:
        text = (session.recap or table.recap) if table.is_default else table.recap
        initial = {"recap": text}
        if show_notes:
            initial["gm_notes"] = session.gm_notes
            initial["gm_notes_seen"] = session.gm_notes
        form = recap_forms.TableRecapForm(initial=initial, table=table, show_notes=show_notes)

    context = {
        "session": session,
        "club": request.club,
        "can_manage": show_notes,
        "form": form,
        "cancel_url": detail_url,
        "table": table,
        "show_notes": show_notes,
        "show_table": not table.is_default,
        "saved_notes": saved_notes,
    }
    return render(request, "play_sessions/recap_form.html", context)

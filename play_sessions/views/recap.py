"""Views for the recap feature."""

from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.scoping import club_get_object_or_404

from .. import core, recap_forms, table_access
from ..models import PlaySession


@table_access.table_runner_required
def recap_edit(request, club_slug, pk):
    """Edit the recap of one table, and the GM notes for GMs and club admins.

    The table comes from ``?table=<pk>``. Guests edit only their own table.
    Sessions from another club give 404.
    """
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    table = request.table
    show_notes = core.can_manage_sessions(request.user, request.club)
    detail_url = reverse("play_sessions:session_detail", kwargs={"club_slug": club_slug, "pk": pk})

    if request.method == "POST":
        form = recap_forms.TableRecapForm(request.POST, table=table, show_notes=show_notes)
        if form.is_valid():
            recap = form.cleaned_data["recap"]
            with transaction.atomic():
                table.recap = recap
                table.save(update_fields=["recap"])
                fields = []
                if table.is_default:
                    session.recap = recap
                    fields.append("recap")
                if show_notes:
                    session.gm_notes = form.cleaned_data["gm_notes"]
                    fields.append("gm_notes")
                if fields:
                    session.save(update_fields=[*fields, "updated"])
            messages.success(request, "Recap and notes saved." if show_notes else "Recap saved.")
            return redirect(f"{detail_url}#section-recap")
    else:
        text = (session.recap or table.recap) if table.is_default else table.recap
        initial = {"recap": text}
        if show_notes:
            initial["gm_notes"] = session.gm_notes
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
    }
    return render(request, "play_sessions/recap_form.html", context)

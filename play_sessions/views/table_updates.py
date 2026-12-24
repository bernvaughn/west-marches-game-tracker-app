"""Review one table update: change any line, then approve, send back or reject."""

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from accounts.scoping import club_get_object_or_404
from core.once import DUPLICATE_MESSAGE, DuplicateSubmit, use_once_token
from downtime.services import DowntimeError
from ledger.services import LedgerError

from ..models import PlaySession, TableUpdate
from ..table_access import can_finalize_table
from ..table_updates import (
    CLOSED_ALREADY_DONE,
    NoteRequired,
    UpdateDecided,
    approve_update,
    close_waiting_updates,
    reject_update,
    send_back_update,
)
from ..tables import table_link
from ..wrapup import WrapupError, WrapupExists
from ..wrapup_forms import WrapupForm

ACTIONS = ("approve", "send_back", "reject")


class NoteForm(forms.Form):
    note = forms.CharField(
        required=False,
        label="Note for the proposer",
        help_text="Needed to send back.",
        widget=forms.Textarea(attrs={"rows": 3}),
    )


def _proposer(update):
    if update.proposed_by is not None:
        return update.proposed_by.display_name
    if update.connection is not None:
        return update.connection.proposed_by_label
    return "Someone"


def _filled_form(update, session, club):
    form = WrapupForm(session=session, club=club, table=update.table)
    form.initial_from_payload(update.payload)
    return form


@login_required
@require_http_methods(["GET", "POST"])
def table_update(request, club_slug, pk, update_pk):
    club = request.club
    if club is None:
        raise PermissionDenied
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    update = get_object_or_404(
        TableUpdate.objects.for_club(club).select_related(
            "table__session__club", "table__gm", "proposed_by", "connection", "decided_by"
        ),
        pk=update_pk,
        table__session=session,
    )
    table = update.table
    if not can_finalize_table(request.user, table):
        raise PermissionDenied
    here = reverse("play_sessions:table_update", args=[club_slug, pk, update_pk])
    back_url = reverse("play_sessions:session_detail", args=[club_slug, pk])
    context = {
        "session": session,
        "club": club,
        "update": update,
        "table": table,
        "back_url": back_url,
        "proposer": _proposer(update),
        "pending": update.status == TableUpdate.Status.PENDING,
        "wrapup_url": table_link("wrapup", table),
    }

    if not context["pending"]:
        if request.method == "POST":
            messages.info(request, "Someone already decided this update.")
            return redirect(here)
        return render(request, "play_sessions/table_update.html", context)

    form = None
    note_form = NoteForm()
    if request.method == "POST":
        action = request.POST.get("action")
        if action not in ACTIONS:
            return HttpResponseBadRequest("Unknown action.")
        if action == "approve":
            form = WrapupForm(request.POST, session=session, club=club, table=table)
            # An agent takes no attendance, so the payload's played list counts as marked.
            played = set(update.payload.get("played", []))
            form.marked = form.marked or bool(played & set(form.characters))
            if form.is_valid():
                try:
                    with transaction.atomic():
                        use_once_token(request)
                        approve_update(update, request.user, form.wrapup_data())
                except DuplicateSubmit:
                    messages.info(request, DUPLICATE_MESSAGE)
                    return redirect(here)
                except WrapupExists:
                    with transaction.atomic():
                        close_waiting_updates(table, request.user, CLOSED_ALREADY_DONE)
                    messages.info(
                        request,
                        "This table is already wrapped up, so the update was closed.",
                    )
                    return redirect(table_link("wrapup", table))
                except UpdateDecided as exc:
                    messages.info(request, str(exc))
                    return redirect(here)
                except (WrapupError, LedgerError, DowntimeError) as exc:
                    form.add_error(None, str(exc))
                else:
                    messages.success(request, "Update approved and applied.")
                    return redirect(table_link("wrapup", table))
        else:
            note_form = NoteForm(request.POST)
            note = request.POST.get("note", "")
            try:
                with transaction.atomic():
                    use_once_token(request)
                    if action == "send_back":
                        send_back_update(update, request.user, note)
                        done = "Sent back with your note."
                    else:
                        reject_update(update, request.user, note)
                        done = "Update rejected."
            except DuplicateSubmit:
                messages.info(request, DUPLICATE_MESSAGE)
                return redirect(here)
            except UpdateDecided as exc:
                messages.info(request, str(exc))
                return redirect(here)
            except NoteRequired as exc:
                note_form.is_valid()
                note_form.add_error("note", str(exc))
            else:
                messages.success(request, done)
                return redirect(back_url)

    if form is None:
        form = _filled_form(update, session, club)
    context.update(form=form, note_form=note_form, give_text=form.give_text())
    return render(request, "play_sessions/table_update.html", context)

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
from player_characters.about import about_section
from player_characters.models import Character

from ..core import character_is_active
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
    taken_parcels,
)
from ..tables import table_link
from ..wrapup import WrapupError, WrapupExists
from ..wrapup_forms import WrapupForm, split_ids_from_payload
from ..wrapup_split import join_and

ACTIONS = ("approve", "send_back", "reject")


class NoteForm(forms.Form):
    note = forms.CharField(
        required=False,
        label="Note for the proposer",
        help_text="Needed to send back.",
        widget=forms.Textarea(attrs={"rows": 2}),
    )


def _proposer(update):
    if update.proposed_by is not None:
        return update.proposed_by.display_name
    if update.connection is not None:
        return update.connection.proposed_by_label
    return "Someone"


def _named_ids(payload):
    ids = list(payload.get("played", []))
    ids += [line.get("character_id") for line in payload.get("characters", [])]
    return [pk for pk in dict.fromkeys(ids) if isinstance(pk, int)]


def _form(update, session, club, data=None):
    split_ids = data.getlist("splits") if data is not None else None
    if split_ids is None:
        split_ids = split_ids_from_payload(update.payload)
    return WrapupForm(
        data,
        session=session,
        club=club,
        table=update.table,
        include_ids=_named_ids(update.payload),
        allow_one_time=True,
        split_ids=split_ids,
    )


def _taken_text(names):
    verb = "was" if len(names) == 1 else "were"
    return (
        f"{join_and(names)} {verb} already used by another table, so you cannot approve "
        "this update. Send it back so the GM can choose again."
    )


def _skipped(update, form, club):
    """(name, reason) for each named character the review page cannot show."""
    missing = [pk for pk in _named_ids(update.payload) if pk not in form.characters]
    found = {c.pk: c for c in Character.objects.filter(club=club, pk__in=missing)}
    elsewhere = form._seated_elsewhere()
    out = []
    for pk in missing:
        char = found.get(pk)
        if char is None:
            out.append((f"Character {pk}", "is not in this club any more"))
        elif char.is_dead:
            out.append((char.name, "has died since the update was sent"))
        elif char.is_archived:
            out.append((char.name, "has been retired since the update was sent"))
        elif not character_is_active(char):
            out.append((char.name, "is no longer active"))
        elif pk in elsewhere:
            out.append((char.name, "played at another table of this session"))
        else:
            out.append((char.name, "cannot be shown here"))
    return out


def _filled_form(update, session, club):
    form = _form(update, session, club)
    form.initial_from_payload(update.payload)
    return form


def _own_ids(table, form):
    """Pks of rows owned by the table's guest GM. They get no reward at their own table."""
    if not table.gm_is_guest or table.gm_id is None:
        return set()
    return {
        row.character.pk
        for row in form.rows
        if row.character.owner is not None and row.character.owner.user_id == table.gm_id
    }


def _signed(value):
    """Review shows raw form values, which can be strings or integers."""
    text = str(value).strip()
    return text if text.startswith(("-", "+")) else f"+{text}"


def _summary(form, own_ids):
    """One dict per played row: what the update proposes for that character."""
    wanted = {
        sub["item"].value()
        for row in form.rows
        if row.is_played
        for sub in row.formset.forms
        if sub["item"].value()
    }
    names = {str(i.pk): i.name for i in form.items.filter(pk__in=[w for w in wanted if w])}
    out = []
    for row in form.rows:
        if not row.is_played:
            continue
        extras = []
        if row.coins_text:
            extras.append(f"+{row.coins_text}")
        if xp := row.xp.value():
            extras.append(f"{_signed(xp)} XP")
        if row.points and (points := row.points.value()):
            amount = _signed(points)
            unit = "point" if amount in ("+1", "-1") else "points"
            extras.append(f"{amount} {unit}")
        for sub in row.formset.forms:
            pk = sub["item"].value()
            if pk:
                name = names.get(str(pk), "An item")
                extras.append(f"{sub['quantity'].value() or 1} × {name}")
        shares = []
        if row.split_target:
            for block in form.split_blocks:
                parts = [
                    piece.text(block.share(row, piece))
                    for piece in block.pieces
                    if block.share(row, piece)
                ]
                if parts:
                    shares.append((block.parcel.name, ", ".join(parts)))
        out.append(
            {
                "splits": shares,
                "name": row.character.name,
                "player_name": row.player_name,
                "no_reward": row.character.pk in own_ids,
                "text": ", ".join(extras),
            }
        )
    return out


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
    taken = taken_parcels(update.payload, club)
    if request.method == "POST":
        action = request.POST.get("action")
        if action not in ACTIONS:
            return HttpResponseBadRequest("Unknown action.")
        if action == "approve":
            form = _form(update, session, club, request.POST)
            # An agent takes no attendance, so the payload's played list counts as marked.
            played = set(update.payload.get("played", []))
            form.marked = form.marked or bool(played & set(form.characters))
            if taken:
                form.is_valid()
                form.add_error(None, _taken_text(taken))
            elif form.is_valid():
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

    form_open = form is not None and bool(form.errors)
    shown = _filled_form(update, session, club)
    if form is None:
        form = shown
    own_ids = _own_ids(table, form)
    if shown.initial.get("visited_tiles"):
        labels = dict(shown.fields["visited_tiles"].choices)
        context["proposed_tiles"] = [labels[v] for v in shown.initial["visited_tiles"]]
    if shown.initial.get("locations"):
        context["proposed_locations"] = (
            shown.fields["locations"]
            .queryset.filter(pk__in=shown.initial["locations"])
            .order_by("name")
        )
        context["proposed_kind"] = dict(shown.fields["credit_kind"].choices)[
            shown["credit_kind"].value()
        ]
    context.update(
        summary=_summary(shown, own_ids),
        own_ids=own_ids,
        recap=update.payload.get("recap") or "",
        form_open=form_open,
        form=form,
        about=about_section(
            request.user,
            club,
            [r.character for r in form.rows],
            {r.character.pk for r in form.rows if r.is_played},
        ),
        note_form=note_form,
        skipped=_skipped(update, form, club),
        give_text=form.give_text(),
        taken_text=_taken_text(taken) if taken else "",
        split_left=[(b.parcel.name, b.unassigned_text) for b in shown.split_blocks],
    )
    return render(request, "play_sessions/table_update.html", context)

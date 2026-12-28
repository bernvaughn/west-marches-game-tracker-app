"""The one-screen wrap-up: one form, one save."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from accounts.permissions import can_see_gm_details, is_club_admin, is_game_master
from accounts.scoping import club_get_object_or_404
from core.once import DUPLICATE_MESSAGE, DuplicateSubmit, use_once_token
from downtime.services import DowntimeError, InsufficientPoints
from ledger.parcels import parcel_from_query, parcels_for
from ledger.services import LedgerError
from player_characters.access import owns_character
from player_characters.xp_levels import level_for_xp
from rewards.wrapup import mark_handled, merge_into, open_requests, reopen_for, ticked_pks

from .. import table_access, tables
from ..models import PlaySession, SessionSettings, SessionWrapup, TableUpdate
from ..table_updates import (
    CLOSED_BY_WRAPUP,
    PayloadError,
    close_waiting_updates,
    validate_payload,
)
from ..wrapup import WrapupError, WrapupExists, WrapupNotUndoable, save_wrapup, undo_wrapup
from ..wrapup_forms import WrapupForm


def wrapup_summary(wrapup):
    """Who saved the wrap-up and what each character got. Prefetched, so no per-row queries."""
    wrapup = (
        SessionWrapup.objects.select_related("created_by")
        .prefetch_related(
            "ledger_entries__lines__item",
            "ledger_entries__character",
            "point_entries__character",
            "xp_awards__character",
        )
        .get(pk=wrapup.pk)
    )
    rows = {}

    def row(character):
        return rows.setdefault(
            character.pk,
            {"character": character, "coins": 0, "items": {}, "xp": 0, "points": 0},
        )

    for entry in wrapup.ledger_entries.all():
        r = row(entry.character)
        for line in entry.lines.all():
            if line.coins:
                r["coins"] += line.coins
            if line.item_id:
                item, qty = r["items"].get(line.item_id, (line.item, 0))
                r["items"][line.item_id] = (item, qty + line.quantity)
    for entry in wrapup.point_entries.all():
        row(entry.character)["points"] += entry.delta
    for award in wrapup.xp_awards.all():
        row(award.character)["xp"] += award.amount
    for r in rows.values():
        r["items"] = list(r["items"].values())
    ordered = sorted(rows.values(), key=lambda r: r["character"].name.lower())
    return {"wrapup": wrapup, "by": wrapup.created_by, "when": wrapup.created, "rows": ordered}


def level_ups(characters):
    """Characters whose XP is past their stored level, by name, with the level they can reach."""
    found = []
    for char in characters:
        if char.is_dead or char.archived_at is not None or char.level is None:
            continue
        reach = level_for_xp(char.xp or 0)
        if char.level < reach:
            found.append({"name": char.name, "to": reach})
    return sorted(found, key=lambda r: r["name"].lower())


def _mark_dead_flags(form, user, club):
    """Flag each row whose character this user may mark as dead (same rule as can_mark_dead)."""
    allowed_all = user.is_superuser or can_see_gm_details(user, club)
    for row in form.rows:
        char = row.character
        row.can_mark_dead = not char.is_dead and (allowed_all or owns_character(user, char))


def _request_flags(form, requests, ticked):
    """Mark each row that has a reward request the GM will add. GET ticks them all."""
    for req in requests:
        if ticked is None or req.pk in ticked:
            for row in form.rows:
                if row.character.pk == req.character_id:
                    row.has_request = True


def _payload_from_data(data):
    """Turn the form's wrap-up data into a table update payload. It has no map credits."""
    played = [char.pk for char, did in data.played.items() if did]
    lines = []
    for char in data.played:
        if not data.played[char]:
            continue
        coins = sum(line.coins for line in data.loot.get(char, []) if line.coins)
        items = [
            {"item_id": line.item.pk, "quantity": line.quantity}
            for line in data.loot.get(char, [])
            if line.item is not None
        ]
        line = {"character_id": char.pk}
        if char in data.xp:
            line["xp"] = data.xp[char]
        if char in data.points:
            line["points"] = data.points[char]
        if coins:
            line["coins_cp"] = coins
        if items:
            line["items"] = items
        if len(line) > 1:
            lines.append(line)
    return {"played": played, "characters": lines, "recap": data.recap or ""}


def _sent_back(table, user):
    """Return the table's newest update when a GM sent it back to this user, else None."""
    newest = TableUpdate.objects.filter(table=table).select_related("decided_by").first()
    if (
        newest is not None
        and newest.status == TableUpdate.Status.RETURNED
        and newest.proposed_by_id == user.pk
    ):
        return newest
    return None


@login_required
@require_http_methods(["GET", "POST"])
def wrapup(request, club_slug, pk):
    club = request.club
    if club is None:
        raise PermissionDenied
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    table = table_access.resolve_table(request, session)
    user = request.user
    can_run = table_access.can_run_table(user, table)
    finalize = can_run and table_access.can_finalize_table(user, table)
    guest = can_run and not finalize
    if not can_run:
        may_look = (
            request.method == "GET"
            and not session.cancelled
            and (
                is_game_master(user, club)
                or is_club_admin(user, club)
                or (table.gm_is_guest and table.gm_id == user.pk)
            )
        )
        if not may_look:
            raise PermissionDenied
    mode = "gm" if finalize else "guest" if guest else "read_only"
    here = tables.table_link("wrapup", table)
    if session.cancelled:
        messages.error(request, "A canceled session cannot be wrapped up.")
        return redirect("play_sessions:session_detail", club_slug=club_slug, pk=pk)

    active = tables.table_wrapup(table)
    state = tables.table_state(table)
    context = {
        "session": session,
        "club": club,
        "table": table,
        "mode": mode,
        "state": state,
        "state_label": table_access.state_label(user, table, state),
        "show_table": not table.is_default,
        "table_characters": tables.table_characters(table),
        "back_url": reverse("play_sessions:session_detail", args=[club_slug, pk]),
        "attendance_url": tables.table_link("attendance", table),
        "can_undo": finalize,
    }
    if state == tables.WAITING and table_access.can_finalize_table(user, table):
        waiting = tables.pending_update(table)
        if waiting:
            context["pending_update"] = waiting
            context["review_url"] = reverse(
                "play_sessions:table_update", args=[club_slug, pk, waiting.pk]
            )
    sent_back = _sent_back(table, user) if mode in ("gm", "guest") else None
    context["sent_back"] = sent_back
    if active and request.method == "GET":
        context["summary"] = wrapup_summary(active)
        context["level_ups"] = level_ups(context["table_characters"])
        return render(request, "play_sessions/wrapup.html", context)
    if mode == "read_only":
        return render(request, "play_sessions/wrapup.html", context)
    if mode == "guest" and state == tables.WAITING:
        if request.method == "POST":
            messages.info(request, "Waiting for another GM.")
            return redirect(here)
        return render(request, "play_sessions/wrapup.html", context)

    parcel = parcel_from_query(request) if request.method == "GET" else None
    kwargs = {"session": session, "club": club, "table": table, "blank_rows": 1}
    ticked = ()
    if request.method == "POST":
        form = WrapupForm(request.POST, **kwargs)
        ticked = ticked_pks(request.POST) if mode == "gm" else ()
        if form.is_valid() and mode == "guest":
            odd = form.odd_amounts()
            try:
                with transaction.atomic():
                    use_once_token(request)
                    payload = _payload_from_data(form.wrapup_data())
                    try:
                        cleaned = validate_payload(payload, table, user)
                    except PayloadError as exc:
                        for sentence in exc.errors:
                            form.add_error(None, sentence)
                    else:
                        TableUpdate.objects.create(
                            table=table,
                            source=TableUpdate.Source.GUEST,
                            proposed_by=user,
                            payload=cleaned,
                        )
                        messages.success(request, "Sent. Waiting for a GM to approve it.")
                        for sentence in odd:
                            messages.warning(request, sentence)
                        return redirect(here)
            except DuplicateSubmit:
                messages.info(request, DUPLICATE_MESSAGE)
                return redirect(here)
            except IntegrityError:
                messages.info(request, "Waiting for another GM.")
                return redirect(here)
        elif form.is_valid():
            odd = form.odd_amounts()
            try:
                with transaction.atomic():
                    use_once_token(request)
                    data = form.wrapup_data()
                    merge_into(data, ticked, session)
                    saved = save_wrapup(session, user, data, table=table)
                    close_waiting_updates(table, user, CLOSED_BY_WRAPUP)
                    mark_handled(ticked, saved, user)
            except DuplicateSubmit:
                messages.info(request, DUPLICATE_MESSAGE)
                return redirect(here)
            except WrapupExists:
                messages.info(request, "This table is already wrapped up.")
                return redirect(here)
            except (WrapupError, LedgerError, DowntimeError) as exc:
                form.add_error(None, str(exc))
            else:
                if tables.tables_for(session).count() > 1:
                    messages.success(request, f"{table.label} wrapped up.")
                else:
                    messages.success(request, "Session wrapped up.")
                for sentence in odd:
                    messages.warning(request, sentence)
                return redirect(here)
    else:
        form = WrapupForm(parcel=parcel, **kwargs)
        if sent_back is not None:
            form.initial_from_payload(sent_back.payload)

    award_points = (
        SessionSettings.objects.filter(club=club).values_list("award_points", flat=True).first()
        or 0
    )
    _mark_dead_flags(form, user, club)
    requests = open_requests(session, table) if mode == "gm" else []
    wrapup_ticked = set(ticked) if request.method == "POST" else None
    _request_flags(form, requests, wrapup_ticked)
    context.update(
        form=form,
        here=here,
        parcels=parcels_for(club),
        selected_parcel=parcel_from_query(request),
        award_points=award_points,
        give_text=form.give_text(),
        wrapup_requests=requests,
        wrapup_ticked=wrapup_ticked,
    )
    return render(request, "play_sessions/wrapup.html", context)


UNDONE_MESSAGE = (
    "Wrap-up undone. Loot, downtime points and XP were taken back. "
    "Attendance, the recap and map credit stay."
)


@table_access.table_runner_required
@require_POST
def wrapup_undo(request, club_slug, pk):
    """Take back the awards of the table's active wrap-up. All or nothing."""
    table = request.table
    if not table_access.can_finalize_table(request.user, table):
        raise PermissionDenied
    here = tables.table_link("wrapup", table)
    try:
        with transaction.atomic():
            use_once_token(request)
            active = tables.table_wrapup(table)
            if active is None:
                messages.info(request, "Nothing to undo.")
                return redirect(here)
            undo_wrapup(active, request.user)
            reopen_for(active)
    except DuplicateSubmit:
        messages.info(request, DUPLICATE_MESSAGE)
    except (WrapupNotUndoable, InsufficientPoints) as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, UNDONE_MESSAGE)
    return redirect(here)

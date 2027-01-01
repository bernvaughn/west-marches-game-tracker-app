"""The one-screen wrap-up: one form, one save."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.views.decorators.http import require_http_methods, require_POST

from accounts.permissions import can_see_gm_details, is_club_admin, is_game_master
from accounts.scoping import club_get_object_or_404
from core.once import DUPLICATE_MESSAGE, DuplicateSubmit, use_once_token
from downtime.services import DowntimeError, InsufficientPoints
from ledger.lines import merged_items
from ledger.parcels import (
    parcel_from_query,
    parcels_for,
    placed_parcels_for,
    shared_parcels_for,
)
from ledger.services import LedgerError
from map.models import Location, LocationCredit
from player_characters.about import about_section
from player_characters.access import owns_character
from player_characters.xp_levels import level_for_xp
from rewards.wrapup import mark_handled, merge_into, open_requests, reopen_for, ticked_pks

from .. import table_access, tables
from ..models import PlaySession, SessionSettings, SessionWrapup, TableUpdate
from ..table_updates import (
    CLOSED_BY_WRAPUP,
    PayloadError,
    close_waiting_updates,
    dismiss_sent_back_notices,
    validate_payload,
)
from ..wrapup import WrapupError, WrapupExists, WrapupNotUndoable, save_wrapup, undo_wrapup
from ..wrapup_forms import WrapupForm, split_ids_from_payload, tile_labels


def credited_location_groups(club, credited):
    """Names of the saved credited locations, grouped by kind. One query, none when empty."""
    if not credited:
        return []
    ids = {c["location_id"] for c in credited}
    names = dict(
        Location.objects.filter(pk__in=ids, tile__map__club=club).values_list("pk", "name")
    )
    groups = []
    for kind, label in LocationCredit.Kind.choices:
        found = [
            names[c["location_id"]]
            for c in credited
            if c["kind"] == kind and c["location_id"] in names
        ]
        if found:
            groups.append((label, found))
    return groups


def wrapup_summary(wrapup):
    """Who saved the wrap-up and what each character got. Prefetched, so no per-row queries."""
    wrapup = (
        SessionWrapup.objects.select_related("created_by", "session")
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
            {"character": character, "coins": 0, "items": [], "xp": 0, "points": 0},
        )

    for entry in wrapup.ledger_entries.all():
        r = row(entry.character)
        for line in entry.lines.all():
            if line.coins:
                r["coins"] += line.coins
            if line.item_id:
                r["items"].append(line)
    for entry in wrapup.point_entries.all():
        row(entry.character)["points"] += entry.delta
    for award in wrapup.xp_awards.all():
        row(award.character)["xp"] += award.amount
    for r in rows.values():
        r["items"] = merged_items(r["items"])
    ordered = sorted(rows.values(), key=lambda r: r["character"].name.lower())
    keys = [f"{t['map_id']}:{t['q']}:{t['r']}" for t in wrapup.visited_tiles]
    labels = tile_labels(wrapup.session.club, keys)
    return {
        "wrapup": wrapup,
        "by": wrapup.created_by,
        "when": wrapup.created,
        "rows": ordered,
        "tiles": [labels[k] for k in keys if k in labels],
        "locations": credited_location_groups(wrapup.session.club, wrapup.credited_locations),
    }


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


def _split_change(post):
    """Read the split buttons. Gives the parcel ids to keep, the ones to reset and a flag.

    The flag is true when the post only changed the split, so the page shows again unsaved.
    """
    ids = list(dict.fromkeys(post.getlist("splits")))
    if post.get("split_use", "").isdigit():
        new = post["split_use"]
        if new in ids:
            return ids, [], True
        return ids + [new], [new], True
    if post.get("split_do") == "add":
        new = post.get("split_add", "")
        if new.isdigit() and new not in ids:
            return ids + [new], [new], True
        return ids, [], True
    if post.get("split_remove"):
        return [i for i in ids if i != post.get("split_remove")], [], True
    if post.get("split_reset"):
        return ids, [post.get("split_reset")], True
    return ids, [], False


def _ticked_location_ids(form):
    """The pks of the ticked locations: bound data on a post, the initial on a get."""
    value = form["locations"].value() or []
    ids = []
    for v in value:
        pk = getattr(v, "pk", v)
        if str(pk).isdigit():
            ids.append(int(pk))
    return ids


def _location_offers(club, form, selected_parcel):
    """Placed parcels the GM may use now. Leaves out those already in use on this page."""
    in_split = {p.pk for p in form.split_parcels}
    offers = []
    for parcel in placed_parcels_for(club):
        if parcel.pk in in_split:
            continue
        if selected_parcel is not None and parcel.pk == selected_parcel.pk:
            continue
        offers.append({"location": parcel.location, "parcel": parcel})
    offers.sort(key=lambda o: (o["location"].name.lower(), o["parcel"].name.lower()))
    return offers


def _add_offer_urls(here, offers, form, location_ids):
    """Per-character offers reload the page: the split and ticked locations stay in the link."""
    base = [("split", p.pk) for p in form.split_parcels]
    base += [("location", pk) for pk in location_ids]
    if "visited_tiles" in form.fields:
        base.extend(("visited_tiles", v) for v in form["visited_tiles"].value() or [])
        for name in ("other_tiles_map", "other_tiles"):
            if form[name].value():
                base.append((name, form[name].value()))
    if location_ids and form["credit_kind"].value():
        base.append(("credit_kind", form["credit_kind"].value()))
    sep = "&" if "?" in here else "?"
    for offer in offers:
        parcel = offer["parcel"]
        if parcel.is_shared:
            continue
        offer["url"] = here + sep + urlencode([*base, ("parcel", parcel.pk)])


def _payload_from_data(form):
    """Turn the form into a table update payload."""
    data = form.wrapup_data(splits=False)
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
    payload = {"played": played, "characters": lines, "recap": data.recap or ""}
    if form.cleaned_data.get("parcel"):
        payload["parcels"] = [form.cleaned_data["parcel"].pk]
    if data.visits:
        payload["visited_tiles"] = [{"map_id": m.pk, "q": q, "r": r} for m, q, r in data.visits]
    if data.map_credits:
        payload["locations"] = [location.pk for location, _ in data.map_credits]
        payload["credit_kind"] = data.map_credits[0][1]
    splits = form.split_payload()
    if splits:
        payload["splits"] = splits
    return payload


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
        "show_table": not table.is_default or tables.tables_for(session).count() > 1,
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
    sent_back = tables.sent_back_update(table, user) if mode in ("gm", "guest") else None
    context["sent_back"] = sent_back
    if active and request.method == "GET":
        context["summary"] = wrapup_summary(active)
        context["level_ups"] = level_ups(context["table_characters"])
        context["next_table"] = table_access.next_table(user, session, table)
        context["all_done"] = (
            tables.all_wrapped_up(session) and len(tables.counted_tables(session)) > 1
        )
        return render(request, "play_sessions/wrapup.html", context)
    if mode == "read_only":
        return render(request, "play_sessions/wrapup.html", context)
    if mode == "guest" and state == tables.WAITING:
        if request.method == "POST":
            messages.info(request, "Waiting for another GM.")
            return redirect(here)
        return render(request, "play_sessions/wrapup.html", context)

    parcel = parcel_from_query(request, one_time=True)
    kwargs = {
        "session": session,
        "club": club,
        "table": table,
        "blank_rows": 1,
        "allow_one_time": True,
    }
    ticked = ()
    split_ids, resets, split_only = [], [], False
    leftover_ask = ""
    if request.method == "POST":
        data = request.POST
        split_ids, resets, split_only = _split_change(request.POST)
        data = request.POST.copy()
        data.setlist("splits", split_ids)
        form = WrapupForm(data, split_ids=split_ids, **kwargs)
        if resets:
            for name, value in form.even_split_data(resets).items():
                data[name] = value
            form = WrapupForm(data, split_ids=split_ids, **kwargs)
        ticked = ticked_pks(request.POST) if mode == "gm" else ()
        if not split_only and form.is_valid():
            if not request.POST.get("split_leftovers_ok"):
                leftover_ask = form.leftovers_sentence()
        if split_only or leftover_ask:
            pass
        elif form.is_valid() and mode == "guest":
            odd = form.odd_amounts()
            try:
                with transaction.atomic():
                    use_once_token(request)
                    payload = _payload_from_data(form)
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
                        dismiss_sent_back_notices(table)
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
        split_ids = request.GET.getlist("split")
        if sent_back is not None and not split_ids:
            split_ids = split_ids_from_payload(sent_back.payload)
        form = WrapupForm(
            parcel=parcel,
            split_ids=split_ids,
            location_ids=request.GET.getlist("location"),
            **kwargs,
        )
        if sent_back is not None:
            form.initial_from_payload(sent_back.payload)
        if "visited_tiles" in form.fields and (
            "visited_tiles" in request.GET or "other_tiles_map" in request.GET
        ):
            form.preset_tiles(request.GET)
        if form.map_on and "location" in request.GET:
            form.initial["locations"] = form.fields["locations"].initial
            kind = request.GET.get("credit_kind")
            if kind in dict(form.fields["credit_kind"].choices):
                form.initial["credit_kind"] = kind

    award_points = (
        SessionSettings.objects.filter(club=club).values_list("award_points", flat=True).first()
        or 0
    )
    _mark_dead_flags(form, user, club)
    requests = open_requests(session, table) if mode == "gm" else []
    wrapup_ticked = set(ticked) if request.method == "POST" else None
    _request_flags(form, requests, wrapup_ticked)
    offers, offer_location_ids = [], []
    if "locations" in form.fields:
        offer_location_ids = _ticked_location_ids(form)
        offers = _location_offers(club, form, parcel)
        _add_offer_urls(here, offers, form, offer_location_ids)
    context.update(
        location_offers=offers,
        offer_location_ids=offer_location_ids,
        form=form,
        here=here,
        parcels=parcels_for(club, one_time=True),
        shared_parcels=[p for p in shared_parcels_for(club) if p not in form.split_parcels],
        leftover_ask=leftover_ask,
        selected_parcel=parcel,
        award_points=award_points,
        give_text=form.give_text(),
        wrapup_requests=requests,
        wrapup_ticked=wrapup_ticked,
        about=about_section(
            user,
            club,
            [r.character for r in form.rows if r.is_played],
            {r.character.pk for r in form.rows if r.is_played},
        ),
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

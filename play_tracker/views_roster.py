"""The GM table roster page: one table, saved one field at a time."""

from urllib.parse import urlencode

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.permissions import (
    REFUSAL_GM_OR_ADMIN,
    admin_or_gm_required,
    can_see_gm_details,
    club_member_required,
)
from accounts.scoping import club_get_object_or_404
from play_sessions.models import PlaySession
from play_sessions.session_guests import is_session_guest
from play_sessions.table_access import can_run_table, guest_tables
from play_sessions.tables import default_table, my_table, tables_for
from play_sessions.templatetags.play_sessions_tags import session_date

from . import roster

PAGE = "play_tracker/roster.html"
ROW = "play_tracker/_roster_row.html"
HP_STEP_MAX = 9999


def _ids(request):
    ids = [int(v) for v in request.GET.getlist("characters") if v.isdigit()]
    return ids or None


def _others(session):
    """The session's tables other than the club table."""
    return [t for t in tables_for(session) if not t.is_default]


def _table(request, session):
    """The table whose roster is shown, or None for the whole session."""
    others = {t.pk: t for t in _others(session)}
    raw = request.GET.get("table")
    if raw is not None:
        if not raw.isdigit():
            raise Http404
        pk = int(raw)
        if pk == 0 or pk == default_table(session).pk:
            return None
        if pk not in others:
            raise Http404
        return others[pk]
    mine = my_table(request.user, session)
    if mine is not None and mine.pk in others:
        return mine
    return None


def _query(request, ids, sort, table=None, tabled=False):
    pairs = [("characters", i) for i in ids or []]
    if tabled:
        pairs.append(("table", roster.table_key(table)))
    if sort:
        pairs.append(("sort", "initiative"))
    return urlencode(pairs)


def _rows(request, session, ids, sort=False, table=None):
    characters = roster.roster_characters(request, session, ids, table)
    rows = roster.roster_rows(request, session, characters, roster.table_key(table))
    return characters, roster.sort_by_initiative(rows) if sort else rows


def _page_url(request, session, ids, sort, key=None, table=None, tabled=False):
    url = reverse("play_tracker:roster", args=[request.club.slug, session.pk])
    query = _query(request, ids, sort, table, tabled)
    if query:
        url = f"{url}?{query}"
    return f"{url}#row-{key}" if key else url


def _label(table):
    return "Whole session" if table is None else table.label


def _subtitle(request, session, table):
    """The printed header line: title, date, table and GM."""
    parts = [
        session.title,
        session_date(session.starts_at, request.club),
        _label(table),
    ]
    if table is not None and table.gm_id:
        parts.append(f"GM: {table.gm.display_name or 'A GM'}")
    return " · ".join(p for p in parts if p)


def _context(request, session, ids, sort, rows, table=None, tabled=False, **extra):
    query = _query(request, ids, sort, table, tabled)
    choices = []
    if tabled:
        for choice in [None, *_others(session)]:
            url = _page_url(request, session, ids, sort, table=choice, tabled=True)
            choices.append((_label(choice), url, choice == table))
    can_edit = table is None or can_run_table(request.user, table)
    return {
        "session": session,
        "rows": rows,
        "has_about": any(row["about"] for row in rows),
        "conditions": roster.CONDITIONS,
        "query": f"?{query}" if query else "",
        "sort": sort,
        "sort_url": _page_url(request, session, ids, True, table=table, tabled=tabled),
        "unsorted_url": _page_url(request, session, ids, False, table=table, tabled=tabled),
        "back_url": reverse("play_sessions:session_detail", args=[request.club.slug, session.pk]),
        "readonly": not can_edit,
        "view_only": not can_edit,
        "table_label": _label(table),
        "print_subtitle": _subtitle(request, session, table),
        "table_choices": choices,
        **extra,
    }


def _setup(request, session_pk):
    session = club_get_object_or_404(request, PlaySession, pk=session_pk)
    if not can_see_gm_details(request.user, request.club):
        guest = is_session_guest(request.user, session)
        raw = request.GET.get("table")
        if guest and raw in (None, "0"):
            return session, None, False, True
        table = guest_tables(request.user, request.club).filter(session=session).first()
        if table is None or not can_run_table(request.user, table):
            if guest and raw is not None:
                raise Http404
            raise PermissionDenied(REFUSAL_GM_OR_ADMIN)
        if request.GET.get("table", str(table.pk)) != str(table.pk):
            raise Http404
        return session, table, False, True
    table = _table(request, session)
    tabled = bool(_others(session))
    can_edit = table is None or can_run_table(request.user, table)
    return session, table, tabled, can_edit


def _is_fetch(request):
    return bool(request.headers.get("X-Requested-With") or request.headers.get("HX-Request"))


@club_member_required
@require_GET
def roster_page(request, club_slug, session_pk):
    session, table, tabled, _ = _setup(request, session_pk)
    ids = _ids(request)
    sort = request.GET.get("sort") == "initiative"
    _, rows = _rows(request, session, ids, sort, table)
    return render(request, PAGE, _context(request, session, ids, sort, rows, table, tabled))


@club_member_required
@require_POST
def roster_save(request, club_slug, session_pk):
    session, table, tabled, can_edit = _setup(request, session_pk)
    if not can_edit:
        return HttpResponseForbidden("Only the GM of this table can change its roster.")
    ids = _ids(request)
    sort = request.GET.get("sort") == "initiative"
    characters, rows = _rows(request, session, ids, table=table)
    tkey = roster.table_key(table)
    allowed = {c.pk for c in characters}
    key = request.POST.get("key", "")
    by_key = {r["key"]: r for r in rows}
    member = getattr(request, "membership", None)
    try:
        op = request.POST.get("op")
        if op in ("plus", "minus"):
            try:
                amount = int(request.POST.get("amount") or 1)
            except ValueError:
                raise ValidationError("Hit points must change by a whole number.") from None
            if not 0 <= amount <= HP_STEP_MAX:
                raise ValidationError("That is too many hit points at once.")
            if key not in by_key:
                raise ValidationError("Unknown roster row.")
            roster.change_hp(
                session,
                key,
                amount if op == "plus" else -amount,
                by_key[key]["max_hp"],
                member,
                allowed,
                tkey,
            )
        else:
            field = request.POST.get("field", "")
            if field == "conditions":
                value = request.POST.getlist("value")
            else:
                value = request.POST.get("value", "")
            roster.save_field(session, key, field, value, member, allowed, tkey)
    except ValidationError as exc:
        text = " ".join(exc.messages)
        if _is_fetch(request):
            return HttpResponse(text, status=400)
        messages.error(request, text)
        shown = key if key in by_key else None
        return redirect(_page_url(request, session, ids, sort, shown, table, tabled))
    if _is_fetch(request):
        _, fresh = _rows(request, session, ids, table=table)
        row = next(r for r in fresh if r["key"] == key)
        context = _context(request, session, ids, sort, [row], table, tabled, row=row)
        return render(request, ROW, context)
    return redirect(_page_url(request, session, ids, sort, key, table, tabled))


@club_member_required
@require_http_methods(["GET", "POST"])
def roster_clear(request, club_slug, session_pk):
    session, table, tabled, can_edit = _setup(request, session_pk)
    if not can_edit:
        return HttpResponseForbidden("Only the GM of this table can clear its roster.")
    ids = _ids(request)
    sort = request.GET.get("sort") == "initiative"
    if request.method == "POST":
        roster.clear(session, roster.table_key(table))
        messages.success(request, f"Roster cleared for {_label(table)}.")
        return redirect(_page_url(request, session, ids, sort, None, table, tabled))
    _, rows = _rows(request, session, ids, sort, table)
    context = _context(request, session, ids, sort, rows, table, tabled, confirm_clear=True)
    return render(request, PAGE, context)


@admin_or_gm_required
@require_GET
def roster_paper(request, club_slug):
    ids = _ids(request)
    if ids is None:
        characters = []
    else:
        characters = roster.roster_characters(request, None, ids)
    rows = roster.roster_rows(request, None, characters)
    return render(
        request,
        PAGE,
        {
            "session": None,
            "rows": rows,
            "has_about": any(row["about"] for row in rows),
            "conditions": roster.CONDITIONS,
            "query": "",
            "sort": False,
            "back_url": reverse("play_tracker:table_sheets", args=[request.club.slug]),
            "readonly": True,
        },
    )

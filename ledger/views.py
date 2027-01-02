from django.core.paginator import Paginator
from django.db.models import Prefetch
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.apps import is_gm_or_admin
from accounts.permissions import can_see_email, club_member_required
from accounts.scoping import club_get_object_or_404, club_queryset
from downtime.models import DowntimeResult
from play_sessions.core import club_day
from play_sessions.models import SessionWrapup
from player_characters.access import require_inventory_access
from player_characters.models import Character, CharacterStatusChange
from player_characters.selection import selected_character
from rewards.models import RewardGrant

from .filters import LedgerFilterForm
from .lines import merge_item_lines
from .models import LedgerEntry, LedgerLine

PAGE_SIZE = 50
STATUS_PAGE_SIZE = 50


def can_use_club_ledger(request):
    return is_gm_or_admin(request)


def _status_changes_for(request, character=None, form=None):
    """Return a queryset of CharacterStatusChange rows for the club, optionally filtered.

    Filters that make sense: character, player (character__owner),
    date_from/date_to on `date`, recorded_by (by__user).
    Uses form._values() for cleaned, non-empty filter values.
    """
    qs = (
        CharacterStatusChange.objects.for_club(request.club)
        .select_related("character__owner__user", "by__user")
        .order_by("-at", "-id")
    )
    if character is not None:
        qs = qs.filter(character=character)
    if form is not None and form.is_valid():
        v = form._values()
        if "character" in v:
            qs = qs.filter(character=v["character"])
        if "player" in v:
            qs = qs.filter(character__owner=v["player"])
        if "date_from" in v:
            qs = qs.filter(date__gte=v["date_from"])
        if "date_to" in v:
            qs = qs.filter(date__lte=v["date_to"])
        if "recorded_by" in v:
            qs = qs.filter(by__user=v["recorded_by"])
    return qs


def _should_show_status_changes(form):
    """Return True if the status changes section should be shown.

    Ledger-only filters (kind, item, downtime, item_name) hide the section.
    """
    if form is None or not form.is_valid():
        return True
    v = form._values()
    return not any(k in v for k in ("kind", "item", "downtime", "item_name"))


@club_member_required
def index(request, club_slug):
    if not can_use_club_ledger(request):
        character = selected_character(request)
        if character is None:
            return render(request, "ledger/index.html", {"no_character": True})
        return redirect("ledger:character_history", club_slug=request.club.slug, pk=character.pk)
    form = LedgerFilterForm(
        request.GET, request.club, show_email=can_see_email(request.user, request.club)
    )
    qs = (
        form.filter(club_queryset(request, LedgerEntry))
        .select_related(
            "character__owner__user",
            "created_by",
            "shop",
            "agent_batch",
            "source_message",
            "reverses",
            "downtime_result__action",
            "downtime_result__entry",
        )
        .prefetch_related(
            Prefetch("lines", queryset=LedgerLine.objects.select_related("item").order_by("id"))
        )
        .order_by("-date", "-id")
    )
    page_obj = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))

    # Status changes section (separate pagination)
    show_status = _should_show_status_changes(form)
    status_changes = None
    if show_status:
        sc_qs = _status_changes_for(request, form=form)
        status_page_obj = Paginator(sc_qs, STATUS_PAGE_SIZE).get_page(
            request.GET.get("status_page")
        )
        status_changes = status_page_obj

    m = request.membership
    return render(
        request,
        "ledger/index.html",
        {
            "form": form,
            "page_obj": page_obj,
            "entries": page_obj.object_list,
            "filter_qs": form.querystring(),
            "is_gm": request.user.is_superuser or bool(m and m.is_game_master),
            "is_admin": request.user.is_superuser or bool(m and m.is_club_admin),
            "status_changes": status_changes,
        },
    )


def _result_lines(result):
    """Reward lines for a downtime result, shaped like ledger lines."""
    lines = []
    entry = result.entry
    if entry is None:
        return lines
    if entry.coins:
        lines.append({"coins": entry.coins, "item": None, "quantity": 0, "signed_units": ""})
    for ei in entry.items.all():
        lines.append(
            {
                "item": ei.item,
                "quantity": ei.quantity,
                "coins": 0,
                "signed_units": f"{ei.quantity:+d}",
            }
        )
    return lines


HISTORY_FILTERS = (
    ("all", "All"),
    ("coins", "Coins"),
    ("items", "Items"),
    ("downtime", "Downtime"),
    ("sessions", "Sessions"),
)


def _session_entry_ids(character):
    """Ids of this character's ledger entries made by a session wrap-up or a session grant."""
    wrapup = SessionWrapup.ledger_entries.through.objects.filter(
        ledgerentry__character=character
    ).values_list("ledgerentry_id", flat=True)
    grants = RewardGrant.ledger_entries.through.objects.filter(
        ledgerentry__character=character, rewardgrant__session__isnull=False
    ).values_list("ledgerentry_id", flat=True)
    return set(wrapup) | set(grants)


def _result_of(entry):
    """The downtime result behind a ledger entry, or None (a reverse one-to-one raises)."""
    return getattr(entry, "downtime_result", None)


def _is_downtime_row(row):
    if row["kind"] == "result":
        return True
    entry = row["entry"]
    if _result_of(entry) is not None:
        return True
    return entry.reverses is not None and _result_of(entry.reverses) is not None


def _filter_rows(rows, kind, character):
    if kind == "coins":
        return [r for r in rows if any(line.coins for line in _lines(r))]
    if kind == "items":
        return [r for r in rows if any(_line_item(line) for line in _lines(r))]
    if kind == "downtime":
        return [r for r in rows if _is_downtime_row(r)]
    if kind == "sessions":
        ids = _session_entry_ids(character)
        return [
            r for r in rows if r["kind"] == "ledger" and (r["id"] in ids or r["reverses_id"] in ids)
        ]
    return rows


def _lines(row):
    return [_LineView(line) for line in row["lines"]]


def _line_item(line):
    return line.item


class _LineView:
    """Read coins and item the same way for a ledger line and a result line dict."""

    def __init__(self, line):
        if isinstance(line, dict):
            self.coins, self.item, self.quantity = line["coins"], line["item"], line["quantity"]
        else:
            self.coins, self.item, self.quantity = line.coins, line.item, line.quantity


def _group_action(row):
    """The action of a plain downtime result row, or None when the row cannot join a run."""
    if row["kind"] == "result":
        return row["action"]
    entry = row["entry"]
    result = _result_of(entry)
    if entry.kind == LedgerEntry.Kind.AWARD and result is not None:
        return result.action
    return None


def _group_rows(rows):
    out = []
    run = []

    def flush():
        if len(run) >= 2:
            views = [_LineView(line) for m in run for line in m["lines"]]
            out.append(
                {
                    "kind": "group",
                    "date": run[0]["date"],
                    "action": run[0]["_action"],
                    "count": len(run),
                    "rows": list(run),
                    "total_coins": sum(v.coins for v in views),
                    "total_items": sum(v.quantity for v in views if v.item),
                }
            )
        else:
            out.extend(run)
        run.clear()

    for row in rows:
        action = _group_action(row)
        if action is not None and run and run[0]["_action"].pk == action.pk:
            row["_action"] = action
            run.append(row)
            continue
        flush()
        if action is not None:
            row["_action"] = action
            run.append(row)
        else:
            out.append(row)
    flush()
    return out


def _history_filters(request, kind):
    base = request.GET.copy()
    base.pop("page", None)
    base.pop("kind", None)
    out = []
    for key, label in HISTORY_FILTERS:
        params = base.copy()
        if key != "all":
            params["kind"] = key
        qs = params.urlencode()
        out.append({"label": label, "url": f"?{qs}" if qs else "?", "active": key == kind})
    return out


@club_member_required
def character_history(request, club_slug, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    require_inventory_access(request.user, character)
    kind = request.GET.get("kind")
    if kind not in {k for k, _ in HISTORY_FILTERS}:
        kind = "all"
    entries = (
        LedgerEntry.objects.filter(character=character)
        .select_related(
            "created_by",
            "reverses__downtime_result",
            "other_character",
            "downtime_result__action",
            "downtime_result__entry",
        )
        .prefetch_related(
            Prefetch("lines", queryset=LedgerLine.objects.select_related("item").order_by("id"))
        )
    )
    # Completed adventure results with a saved path but no ledger award are
    # paged into the character's history so the saved choices are recorded.
    results = [
        r
        for r in DowntimeResult.objects.filter(character=character, ledger_entry__isnull=True)
        .select_related("action", "entry")
        .prefetch_related("entry__items__item")
        if r.path
    ]

    timeline = []
    for e in entries:
        kind_display = e.get_kind_display()
        if e.kind == LedgerEntry.Kind.TRANSFER and e.other_character_id:
            moved_out = any((ln.coins or 0) < 0 or (ln.quantity or 0) < 0 for ln in e.lines.all())
            direction = "to" if moved_out else "from"
            kind_display = f"Moved {direction} {e.other_character.name}"
        timeline.append(
            {
                "kind": "ledger",
                "date": e.date,
                "id": e.pk,
                "kind_display": kind_display,
                "reverses_id": e.reverses_id,
                "entry": e,
                "lines": merge_item_lines(e.lines.all()),
                "created_by": e.created_by,
                "via_agent": e.via_agent,
            }
        )
    for r in results:
        timeline.append(
            {
                "kind": "result",
                "date": club_day(request.club, r.created),
                "id": r.pk,
                "kind_display": "Downtime",
                "reverses_id": None,
                "entry": None,
                "lines": _result_lines(r),
                "created_by": None,
                "via_agent": False,
                "path": r.path,
                "action": r.action,
            }
        )
    timeline.sort(key=lambda row: (row["date"], row["kind"] == "ledger", row["id"]), reverse=True)
    timeline = _group_rows(_filter_rows(timeline, kind, character))
    page_obj = Paginator(timeline, PAGE_SIZE).get_page(request.GET.get("page"))

    # Status changes for this character (separate pagination)
    sc_qs = _status_changes_for(request, character=character)
    status_page_obj = Paginator(sc_qs, STATUS_PAGE_SIZE).get_page(request.GET.get("status_page"))

    back_url = reverse("characters:detail", args=[request.club.slug, character.pk])
    back_label = "Back to sheet"
    if request.GET.get("from") == "ledger" and can_use_club_ledger(request):
        qs = LedgerFilterForm(request.GET, request.club).querystring()
        page = request.GET.get("ledger_page", "")
        if page.isdigit():
            qs = (qs + "&" if qs else "") + f"page={page}"
        back_url = reverse("ledger:index", args=[request.club.slug]) + (f"?{qs}" if qs else "")
        back_label = "Back to club ledger"
    return render(
        request,
        "ledger/history.html",
        {
            "character": character,
            "page_obj": page_obj,
            "entries": page_obj.object_list,
            "back_url": back_url,
            "back_label": back_label,
            "status_changes": status_page_obj,
            "filters": _history_filters(request, kind),
            "kind": kind,
        },
    )

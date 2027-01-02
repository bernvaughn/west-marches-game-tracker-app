"""Ledger CSV export for club admins."""

from decimal import Decimal

from django.http import HttpResponse

from accounts.permissions import club_admin_required
from accounts.scoping import club_queryset
from core.csv_cells import csv_response
from play_sessions.core import club_today

from .filters import LedgerFilterForm
from .models import LedgerEntry, LedgerLine

HEADER = [
    "entry_id",
    "date",
    "character",
    "player",
    "kind",
    "source_note",
    "item",
    "quantity",
    "coins_gp",
    "recorded_by",
    "via_agent",
    "shop",
    "reverses_entry_id",
]
CENT = Decimal("0.01")


def _person(user):
    return user.display_name or user.email


def _row(line):
    e = line.entry
    return [
        e.pk,
        e.date.isoformat(),
        e.character.name,
        _person(e.character.owner.user),
        e.kind,
        e.note,
        line.item.name if line.item else "",
        line.quantity,
        (Decimal(line.coins) / 100).quantize(CENT),
        _person(e.created_by) if e.created_by else "System",
        "yes" if e.via_agent else "no",
        e.shop.name if e.shop else "",
        e.reverses_id or "",
    ]


@club_admin_required
def ledger_csv(request, club_slug):
    club = request.club
    form = LedgerFilterForm(request.GET, club)
    if form.is_bound and not form.is_valid():
        message = "\n".join(
            f"{name}: {error}" for name, errors in form.errors.items() for error in errors
        )
        return HttpResponse(message, status=400, content_type="text/plain; charset=utf-8")
    entries = form.filter(club_queryset(request, LedgerEntry))
    lines = (
        LedgerLine.objects.filter(entry__in=entries.values("pk"))
        .select_related(
            "entry__character__owner__user",
            "entry__created_by",
            "entry__shop",
            "item",
        )
        .order_by("entry__date", "entry_id", "id")
    )
    filename = f"ledger-{club.slug}-{club_today(club).isoformat()}.csv"
    return csv_response(filename, HEADER, (_row(ln) for ln in lines.iterator(chunk_size=500)))

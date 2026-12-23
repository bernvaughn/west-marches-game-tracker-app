"""What each character got from a session's active wrap-up."""

from django.db.models import Prefetch

from accounts.permissions import can_see_gm_details, membership_in
from core.request_memo import memo
from downtime.models import DowntimePointEntry
from ledger.coins import format_coins
from ledger.models import LedgerEntry, LedgerLine

from .models import SessionWrapup, WrapupXP
from .tables import table_wrapup


def _narrow(queryset, owner, character):
    if owner is not None:
        return queryset.filter(character__owner=owner)
    if character is not None:
        return queryset.filter(character=character)
    return queryset


def _parts(row):
    parts = []
    if row["coins"]:
        parts.append(format_coins(row["coins"]))
    for item, qty in row["items"]:
        parts.append(f"{qty} × {item.name}")
    if row["xp"]:
        parts.append(f"{row['xp']:,} XP")
    if row["points"]:
        n = row["points"]
        parts.append(f"{n} downtime point{'s' if abs(n) != 1 else ''}")
    return parts


def rows(session, *, owner=None, character=None, table=None):
    """One dict per character in the active wrap-ups, by name. Fixed query count.

    Reads every active wrap-up of the session, or only the one of `table`.
    """
    wrapups = SessionWrapup.objects.filter(session=session, undone_at__isnull=True)
    if table is not None:
        active = table_wrapup(table)
        wrapups = wrapups.filter(pk=active.pk if active else None)
    wrapups = wrapups.prefetch_related(
        Prefetch(
            "ledger_entries",
            _narrow(
                LedgerEntry.objects.select_related("character").prefetch_related(
                    Prefetch("lines", LedgerLine.objects.select_related("item"))
                ),
                owner,
                character,
            ),
        ),
        Prefetch(
            "point_entries",
            _narrow(DowntimePointEntry.objects.select_related("character"), owner, character),
        ),
        Prefetch(
            "xp_awards",
            _narrow(WrapupXP.objects.select_related("character"), owner, character),
        ),
    )
    by_character = {}

    def row(char):
        return by_character.setdefault(
            char.pk, {"character": char, "coins": 0, "items": {}, "xp": 0, "points": 0}
        )

    for wrapup in wrapups:
        for entry in wrapup.ledger_entries.all():
            r = row(entry.character)
            for line in entry.lines.all():
                r["coins"] += line.coins or 0
                if line.item_id:
                    r["items"][line.item] = r["items"].get(line.item, 0) + line.quantity
        for entry in wrapup.point_entries.all():
            row(entry.character)["points"] += entry.delta
        for award in wrapup.xp_awards.all():
            row(award.character)["xp"] += award.amount
    result = []
    for r in sorted(by_character.values(), key=lambda r: r["character"].name.lower()):
        r["items"] = list(r["items"].items())
        r["parts"] = _parts(r)
        if r["parts"]:
            result.append(r)
    return result


def for_viewer(user, club, session):
    """Rows this viewer may see: all for GMs and admins, own characters otherwise."""

    def compute():
        if can_see_gm_details(user, club):
            return rows(session)
        membership = membership_in(user, club.pk)
        if membership is None:
            return []
        return rows(session, owner=membership)

    return memo(("session_haul", session.pk, user.pk), compute)


def character_haul(session, character):
    """The haul row for one character, or None."""
    if session is None or character is None:
        return None
    found = rows(session, character=character)
    return found[0] if found else None

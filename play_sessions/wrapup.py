"""Service layer for managing session wrap-ups and XP awards."""

from dataclasses import dataclass, field

from django.db import IntegrityError, transaction
from django.db.models import F
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.features import feature_enabled
from downtime.services import award as award_points
from ledger.models import LootParcel
from ledger.services import LedgerError, Line, record_many
from map.models import HexMap, Location, LocationCredit
from map.services import add_to_credit, record_visits
from play_sessions.core import club_day, club_today
from play_sessions.models import PlaySession, SessionTable, SessionWrapup, WrapupXP
from play_sessions.services_attendance import (
    SeatTaken,
    active_characters,
    save_table_attendance,
)
from play_sessions.tables import default_table, table_characters, table_wrapup
from player_characters.models import Character


class WrapupError(Exception):
    """Base exception for wrap-up errors."""


class WrapupExists(WrapupError):
    """Raised when a wrap-up already exists for the session."""


class WrapupNotUndoable(WrapupError):
    """Raised when a wrap-up cannot be undone."""


@dataclass
class WrapupData:
    """Container for data needed to perform a wrap-up."""

    played: dict[Character, bool] = field(default_factory=dict)
    recap: str | None = None
    loot: dict[Character, list[Line]] = field(default_factory=dict)
    xp: dict[Character, int] = field(default_factory=dict)
    points: dict[Character, int] = field(default_factory=dict)
    map_credits: list[tuple[Location, str]] = field(default_factory=list)
    visits: list[tuple[HexMap, int, int]] = field(default_factory=list)
    parcels: list[LootParcel] = field(default_factory=list)
    also_ids: set[int] = field(default_factory=set)


def save_wrapup(session: PlaySession, by, data: WrapupData, table=None) -> SessionWrapup:
    """Atomic service function to save one table's wrap-up.

    With no table, the session's default (club) table is used.
    """
    if session.cancelled:
        raise WrapupError("Cannot wrap up a canceled session.")

    table = table or default_table(session)
    if table.session_id != session.pk:
        raise WrapupError("That table belongs to another session.")

    # Lock the table row; refuse an active wrap-up for this table
    session = PlaySession.objects.get(pk=session.pk)
    table = SessionTable.objects.select_for_update().get(pk=table.pk)
    if table_wrapup(table) is not None:
        raise WrapupExists("This table is already wrapped up.")

    # Validate before any write
    club = session.club
    for character in data.played.keys():
        if character.club_id != club.id:
            raise WrapupError(f"Character {character} is not in the session's club.")
    for character, lines in data.loot.items():
        if character.club_id != club.id:
            raise WrapupError(f"Character {character} is not in the session's club.")
        for line in lines:
            if line.item and line.item.club_id != club.id:
                raise WrapupError(f"Item {line.item} is not in the session's club.")
    for location, kind in data.map_credits:
        if location.tile.map.club_id != club.id:
            raise WrapupError(f"Location {location} is not in the session's club.")
        if kind not in LocationCredit.Kind.values:
            raise WrapupError(f"Invalid map credit kind: {kind}")

    for hex_map, _q, _r in data.visits:
        if hex_map.club_id != club.id:
            raise WrapupError(f"Map {hex_map} is not in the session's club.")

    # Loot lines, XP and points must be positive (0 entries dropped, negative raises)
    for _character, lines in data.loot.items():
        for line in lines:
            if line.coins is not None and line.coins <= 0 and line.item is None:
                raise WrapupError("Loot coins must be positive.")
            if line.item and line.quantity is not None and line.quantity <= 0:
                raise WrapupError("Loot quantity must be positive.")
    for _character, amount in data.xp.items():
        if amount <= 0:
            raise WrapupError("XP amount must be positive.")
    for _character, amount in data.points.items():
        if amount <= 0:
            raise WrapupError("Points amount must be positive.")

    # Points given while downtime feature is off raises WrapupError
    if data.points and not feature_enabled(club, "downtime"):
        raise WrapupError("Downtime is off in this club.")

    # wrapup will be created after played check

    # Do all writes inside a single atomic transaction
    try:
        with transaction.atomic():
            # Attendance: if data.played not empty, save attendance
            if data.played:
                seated = table_characters(table).exclude(pk__in=[c.pk for c in data.played])
                active_pks = {c.pk for c in active_characters(club, session)}
                missing = [c for c in seated if c.pk in active_pks]
                if missing:
                    names = ", ".join(str(c) for c in missing)
                    raise WrapupError(
                        f"{names} is seated at this table but is not on this form. "
                        "Reload the page and check who played."
                    )
                played_pks = {c.pk for c, p in data.played.items() if p}
                try:
                    save_table_attendance(table, played_pks, by, also_ids=data.also_ids)
                except SeatTaken as exc:
                    raise WrapupError(str(exc)) from exc

            # Read back who played at this table
            played = set(table_characters(table).values_list("pk", flat=True))

            # Any character in loot, xp, or points not in played raises WrapupError
            for character in data.loot.keys():
                if character.pk not in played:
                    raise WrapupError(f"{character} did not play at this table.")
            for character in data.xp.keys():
                if character.pk not in played:
                    raise WrapupError(f"{character} did not play at this table.")
            for character in data.points.keys():
                if character.pk not in played:
                    raise WrapupError(f"{character} did not play at this table.")
            if (data.map_credits or data.visits) and not played:
                raise WrapupError("Mark who played first.")

            # Create the SessionWrapup
            wrapup = SessionWrapup.objects.create(
                session=session,
                table=table,
                created_by=by,
                visited_tiles=[{"map_id": m.pk, "q": q, "r": r} for m, q, r in data.visits],
                credited_locations=[
                    {"location_id": loc.pk, "kind": kind} for loc, kind in data.map_credits
                ],
            )

            # Claim in a single conditional write. A stale second save rolls back.
            for parcel in data.parcels:
                claimed = (
                    LootParcel.objects.for_club(club)
                    .filter(
                        pk=parcel.pk,
                        one_time=True,
                        given_out_wrapup=None,
                    )
                    .update(given_out_wrapup=wrapup)
                )
                if not claimed:
                    raise WrapupError(f"{parcel.name} was already given out or is unavailable.")

            # Recap: the table's own; the club table also keeps the session recap
            if data.recap is not None:
                table.recap = data.recap
                table.save(update_fields=["recap"])
                if table.is_default:
                    session.recap = data.recap
                    session.save(update_fields=["recap", "updated"])

            # Day and note
            day = club_day(club, session.starts_at)
            note = f"Wrap-up: {session.title}"

            # Loot: record_many with one AWARD spec per character
            loot_entries = []
            for character, lines in data.loot.items():
                entries = record_many(
                    specs=[
                        {
                            "kind": "award",
                            "date": day,
                            "actor": by,
                            "club": club,
                            "character": character,
                            "lines": lines,
                            "note": note,
                        }
                    ]
                )
                loot_entries.extend(entries)
            if loot_entries:
                wrapup.ledger_entries.add(*[e.pk for e in loot_entries])

            # Points: per character award_points
            point_entries = []
            for character, amount in data.points.items():
                entries = award_points(
                    character,
                    amount,
                    note=note,
                    date=day,
                    by=by,
                    kind="award",
                    source=f"wrapup:{wrapup.pk}",
                    club=club,
                )
                point_entries.extend(entries)
            if point_entries:
                wrapup.point_entries.add(*[e.pk for e in point_entries])

            # XP: per character create WrapupXP and update Character.xp
            for character, amount in data.xp.items():
                WrapupXP.objects.create(wrapup=wrapup, character=character, amount=amount)
                Character.objects.filter(pk=character.pk).update(xp=Coalesce(F("xp"), 0) + amount)

            # Map: per (location, kind) add_to_credit
            for location, kind in data.map_credits:
                characters = Character.objects.filter(pk__in=played)
                add_to_credit(location, kind, characters, date=day)

            # Visits: every character who played gets each tile (existing visits stay)
            for hex_map, q, r in data.visits:
                record_visits(hex_map, q, r, Character.objects.filter(pk__in=played), date=day)

    except IntegrityError as exc:
        raise WrapupExists("This table is already wrapped up (race condition).") from exc

    return wrapup


def undo_wrapup(wrapup: SessionWrapup, by) -> SessionWrapup:
    """Undo a wrap-up, reversing awards in one transaction."""
    wrapup = SessionWrapup.objects.select_for_update().get(pk=wrapup.pk)
    if wrapup.undone_at is not None:
        raise WrapupNotUndoable("This wrap-up is already undone.")

    session = wrapup.session
    club = session.club

    with transaction.atomic():
        # XP check first: lock the XP characters
        xp_awards = list(
            wrapup.xp_awards.select_related("character")
            .select_for_update()
            .order_by("character__pk")
        )
        for xp_award in xp_awards:
            character = xp_award.character
            if (character.xp or 0) < xp_award.amount:
                raise WrapupNotUndoable(f"{character} has less XP than this wrap-up gave.")

        # Ledger: model on agent_access/services/reversal.py:reverse_batch
        # We'll reuse ledger.services.record_many with REVERSAL kind.
        # Prefetch ledger entries with lines
        ledger_entries = list(wrapup.ledger_entries.prefetch_related("lines__item").order_by("id"))
        reversal_date = club_today(club)
        reversal_specs = []
        for entry in ledger_entries:
            reversal_lines = []
            for line in entry.lines.all():
                if line.coins is not None and line.coins != 0:
                    reversal_lines.append(Line(coins=-line.coins))
                if line.item and line.quantity is not None and line.quantity != 0:
                    reversal_lines.append(Line(item=line.item, quantity=-line.quantity))
            if reversal_lines:
                reversal_specs.append(
                    {
                        "kind": "reversal",
                        "date": reversal_date,
                        "actor": by,
                        "club": club,
                        "character": entry.character,
                        "lines": reversal_lines,
                        "reverses": entry,
                        "note": f"Undo wrap-up: {session.title}",
                    }
                )
        if reversal_specs:
            try:
                record_many(specs=reversal_specs)
            except LedgerError as exc:
                raise WrapupNotUndoable(str(exc)) from exc

        # Points: per point entry, award negative amount with kind="remove"
        point_entries = list(wrapup.point_entries.select_related("character").order_by("id"))
        for entry in point_entries:
            award_points(
                entry.character,
                -entry.delta,
                kind="remove",
                by=by,
                source=f"wrapup:{wrapup.pk}",
                club=club,
            )

        # XP: subtract amount
        for xp_award in xp_awards:
            Character.objects.filter(pk=xp_award.character.pk).update(xp=F("xp") - xp_award.amount)

        # Stamp undone
        wrapup.given_out_parcels.update(given_out_wrapup=None)
        wrapup.undone_at = timezone.now()
        wrapup.undone_by = by
        wrapup.save(update_fields=["undone_at", "undone_by"])

    return wrapup

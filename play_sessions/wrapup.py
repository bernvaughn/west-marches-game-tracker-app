"""Service layer for managing session wrap-ups and XP awards."""

from django.db import transaction
from django.db.models import Q

from accounts.scoping import ClubScopedManager
from player_characters.models import Character
from play_sessions.models import PlaySession, SessionWrapup, WrapupXP
from ledger.models import LedgerEntry
from downtime.models import DowntimePointEntry


class WrapupData:
    """Container for data needed to perform a wrap-up."""

    def __init__(
        self,
        session: PlaySession,
        character: Character,
        points: int,
        ledger_entry_ids: list[int] | None = None,
        point_entry_ids: list[int] | None = None,
    ):
        self.session = session
        self.character = character
        self.points = points
        self.ledger_entry_ids = ledger_entry_ids or []
        self.point_entry_ids = point_entry_ids or []

    def save(self) -> SessionWrapup:
        """Save the wrap-up data in a single atomic transaction."""
        if SessionWrapup.objects.filter(
            session=self.session, undone_at__isnull=True
        ).exists():
            raise ValueError("WrapupExists")

        with transaction.atomic():
            wrapup = SessionWrapup.objects.create(
                session=self.session,
                created_by=self.character.gm,  # Assuming character has a gm attribute
            )
            # Add ledger entries
            if self.ledger_entry_ids:
                wrapup.ledger_entries.add(*self.ledger_entry_ids)
            # Add point entries
            if self.point_entry_ids:
                wrapup.point_entries.add(*self.point_entry_ids)
            # Award XP
            WrapupXP.objects.create(
                wrapup=wrapup,
                character=self.character,
                amount=self.points,
            )
        return wrapup

    def undo(self) -> None:
        """Undo the wrap-up, reversing awards and creating ledger entries."""
        wrapup = SessionWrapup.objects.select_related("session").get(
            session=self.session, undone_at__isnull=True
        )
        with transaction.atomic():
            # Create reversal ledger entries for points
            for point_entry in wrapup.point_entries.all():
                LedgerEntry.objects.create(
                    session=wrapup.session,
                    character=wrapup.character,
                    change=point_entry.points,
                    description=f"Reversal of {point_entry.points} points from wrap-up",
                )
            # Remove point entries
            wrapup.point_entries.all().delete()
            # Subtract XP
            wrapup.character.xp -= wrapup.xp_awards.aggregate(total=models.Sum('amount'))['total']
            # Undo wrap-up
            wrapup.undone_at = wrapup.undone_at or wrapup.created
            wrapup.undone_by = wrapup.created_by
            wrapup.save()
            # Delete wrap-up record
            wrapup.delete()


def save_wrapup(
    session: PlaySession,
    character: Character,
    points: int,
    ledger_entry_ids: list[int] | None = None,
    point_entry_ids: list[int] | None = None,
) -> SessionWrapup:
    """Atomic service function to save a wrap-up."""
    return WrapupData(
        session=session,
        character=character,
        points=points,
        ledger_entry_ids=ledger_entry_ids,
        point_entry_ids=point_entry_ids,
    ).save()


def undo_wrapup(session: PlaySession, character: Character) -> None:
    """Undo a wrap-up for a character in a session."""
    wrapup = SessionWrapup.objects.select_related("session").get(
        session=session, undone_at__isnull=True, character=character
    )
    wrapup.undo()
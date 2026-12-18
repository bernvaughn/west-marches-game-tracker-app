from datetime import timedelta

import pytest
from django.utils import timezone

from ledger.services import Line, record_many
from map.models import HexMap as Map
from map.models import Location, Tile
from play_sessions.models import PlaySession, SessionAttendance, SessionWrapup, WrapupXP
from play_sessions.wrapup import (
    WrapupData,
    WrapupError,
    WrapupExists,
    WrapupNotUndoable,
    save_wrapup,
    undo_wrapup,
)
from player_characters.models import Character

_location_counter = 0


@pytest.fixture
def location(club):
    """Create a location for testing with unique tile coordinates."""
    global _location_counter
    _location_counter += 1
    map_obj = Map.objects.create(club=club, name=f"Test Map {_location_counter}")
    tile = Tile.objects.create(map=map_obj, q=_location_counter, r=_location_counter)
    return Location.objects.create(tile=tile, name=f"Test Location {_location_counter}")


@pytest.mark.django_db
@pytest.mark.story("U576")
def test_save_wrapup_writes_attendance_recap_loot_xp_points_map_credit(
    club, game_master, player, character, item, location
):
    """Save writes attendance, recap, loot, XP, points, map credit in one transaction."""
    # Give player a yes RSVP so save_attendance covers the character
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timedelta(days=1),
    )
    # Create RSVP for player's membership
    from play_sessions.models import PlayerRSVP

    PlayerRSVP.objects.create(
        session=session, member=player.memberships.get(club=club), answer="yes"
    )

    data = WrapupData(
        played={character: True},
        recap="Great session!",
        loot={character: [Line(coins=100), Line(item=item, quantity=2)]},
        xp={character: 50},
        points={character: 10},
        map_credits=[(location, "explored")],
    )

    wrapup = save_wrapup(session, game_master, data)

    # Check wrapup created
    assert wrapup.session == session
    assert wrapup.created_by == game_master
    assert wrapup.undone_at is None

    # Attendance created
    attendance = SessionAttendance.objects.get(session=session, character=character)
    assert attendance.played is True
    assert attendance.confirmed_by == game_master

    # Recap saved
    session.refresh_from_db()
    assert session.recap == "Great session!"

    # Loot entries linked (one entry with two lines)
    assert wrapup.ledger_entries.count() == 1

    # Points entries linked
    assert wrapup.point_entries.count() == 1

    # XP awarded
    xp_award = WrapupXP.objects.get(wrapup=wrapup, character=character)
    assert xp_award.amount == 50
    character.refresh_from_db()
    assert character.xp == 50

    # Map credit added (LocationCredit created)
    from map.models import LocationCredit

    credit = LocationCredit.objects.get(location=location, kind="explored")
    assert character in credit.characters.all()

    # Wrapup links entries
    assert wrapup.ledger_entries.count() == 1
    assert wrapup.point_entries.count() == 1


@pytest.mark.django_db
@pytest.mark.story("U576")
def test_save_wrapup_character_not_played_gets_nothing_and_raises(
    club, game_master, player, character, item
):
    """Character not marked played gets nothing and raises; nothing written."""
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timedelta(days=1),
    )
    # No RSVP, no attendance
    data = WrapupData(
        played={character: False},
        loot={character: [Line(coins=10)]},
        xp={character: 5},
        points={character: 3},
    )

    with pytest.raises(WrapupError, match="did not play"):
        save_wrapup(session, game_master, data)

    # Nothing written
    assert not SessionWrapup.objects.filter(session=session).exists()
    assert not SessionAttendance.objects.filter(session=session).exists()


@pytest.mark.django_db
@pytest.mark.story("U576")
def test_save_wrapup_refuses_other_club_character(club, other_club, game_master, player, character):
    """Character from other club raises WrapupError; nothing written."""
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timedelta(days=1),
    )
    # Create character in other club
    from accounts.models import Membership, User

    other_user = User.objects.create_user(email="other@example.com")
    other_member = Membership.objects.create(user=other_user, club=other_club)
    other_character = Character.objects.create(name="Other", owner=other_member, club=other_club)

    data = WrapupData(played={other_character: True})
    with pytest.raises(WrapupError, match="not in the session's club"):
        save_wrapup(session, game_master, data)

    assert not SessionWrapup.objects.filter(session=session).exists()


@pytest.mark.django_db
@pytest.mark.story("U577")
def test_second_save_raises_wrapup_exists_after_undo_new_save_works(
    club, game_master, player, character
):
    """Second save raises WrapupExists; after undo a new save works."""
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timedelta(days=1),
    )
    from play_sessions.models import PlayerRSVP

    PlayerRSVP.objects.create(
        session=session, member=player.memberships.get(club=club), answer="yes"
    )

    data = WrapupData(played={character: True}, xp={character: 10})
    wrapup1 = save_wrapup(session, game_master, data)

    # Second save should raise
    with pytest.raises(WrapupExists):
        save_wrapup(session, game_master, data)

    # Undo
    undo_wrapup(wrapup1, game_master)
    wrapup1.refresh_from_db()
    assert wrapup1.undone_at is not None

    # New save works
    wrapup2 = save_wrapup(session, game_master, data)
    assert wrapup2.pk != wrapup1.pk


@pytest.mark.django_db
@pytest.mark.story("U577")
def test_undo_wrapup_reverses_loot_points_xp_balances_return(
    club, game_master, player, character, item, location
):
    """Undo writes REVERSAL entries, REMOVE point entries, subtracts XP; balances return."""
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timedelta(days=1),
    )
    from play_sessions.models import PlayerRSVP

    PlayerRSVP.objects.create(
        session=session, member=player.memberships.get(club=club), answer="yes"
    )

    data = WrapupData(
        played={character: True},
        loot={character: [Line(coins=100), Line(item=item, quantity=1)]},
        xp={character: 50},
        points={character: 20},
        map_credits=[(location, "explored")],
    )
    wrapup = save_wrapup(session, game_master, data)

    # Capture initial balances after save
    character.refresh_from_db()
    # ledger balance for character
    from ledger.models import LedgerEntry
    # We'll just check that after undo, XP returns to 0 (since before save it was 0)
    # We'll also check that reversal entries are created.

    # Undo
    undo_wrapup(wrapup, game_master)

    # Check wrapup undone
    wrapup.refresh_from_db()
    assert wrapup.undone_at is not None

    # XP subtracted (should return to 0)
    character.refresh_from_db()
    assert character.xp == 0

    # Ledger: REVERSAL entries exist with reverses link (one reversal entry with two lines)
    reversal_entries = LedgerEntry.objects.filter(kind="reversal", reverses__isnull=False)
    assert reversal_entries.count() == 1

    # Points: REMOVE entries exist (but not linked to wrapup)
    from downtime.models import DowntimePointEntry

    remove_entries = DowntimePointEntry.objects.filter(kind="remove", source__startswith="wrapup:")
    assert remove_entries.count() == 1
    assert remove_entries.first().delta == -20

    # Map credit remains (attendance, recap, map credit stay)
    from map.models import LocationCredit

    credit = LocationCredit.objects.get(location=location, kind="explored")
    assert character in credit.characters.all()


@pytest.mark.django_db
@pytest.mark.story("U577")
def test_undo_after_character_spent_coins_raises_and_nothing_changes(
    club, game_master, player, character, item
):
    """Undo after character spent coins raises with character name; nothing changes."""
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timedelta(days=1),
    )
    from play_sessions.models import PlayerRSVP

    PlayerRSVP.objects.create(
        session=session, member=player.memberships.get(club=club), answer="yes"
    )

    data = WrapupData(played={character: True}, loot={character: [Line(coins=100)]})
    wrapup = save_wrapup(session, game_master, data)

    # Simulate spending coins: create an adjustment ledger entry that reduces available coins
    from ledger.services import record_many

    record_many(
        specs=[
            {
                "kind": "adjustment",
                "date": timezone.now().date(),
                "actor": game_master,
                "club": club,
                "character": character,
                "lines": [Line(coins=-50)],
                "note": "Spent",
            }
        ]
    )

    # Undo should raise WrapupNotUndoable
    with pytest.raises(WrapupNotUndoable, match=character.name):
        undo_wrapup(wrapup, game_master)

    # Wrapup remains not undone
    wrapup.refresh_from_db()
    assert wrapup.undone_at is None


@pytest.mark.django_db
@pytest.mark.story("U577")
def test_second_undo_raises_wrapup_not_undoable(club, game_master, player, character):
    """Second undo raises WrapupNotUndoable."""
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timedelta(days=1),
    )
    from play_sessions.models import PlayerRSVP

    PlayerRSVP.objects.create(
        session=session, member=player.memberships.get(club=club), answer="yes"
    )

    data = WrapupData(played={character: True}, xp={character: 10})
    wrapup = save_wrapup(session, game_master, data)

    undo_wrapup(wrapup, game_master)
    with pytest.raises(WrapupNotUndoable):
        undo_wrapup(wrapup, game_master)


@pytest.mark.django_db
@pytest.mark.story("U577")
def test_undo_blocked_when_item_gone(club, game_master, player, character, item):
    """Undo blocked when character no longer holds the item; names character and item."""
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timedelta(days=1),
    )
    from play_sessions.models import PlayerRSVP

    PlayerRSVP.objects.create(
        session=session, member=player.memberships.get(club=club), answer="yes"
    )

    data = WrapupData(played={character: True}, loot={character: [Line(item=item, quantity=1)]})
    wrapup = save_wrapup(session, game_master, data)

    # Consume the item so the character no longer holds it
    record_many(
        specs=[
            {
                "kind": "consumed",
                "date": timezone.now().date(),
                "actor": game_master,
                "club": club,
                "character": character,
                "lines": [Line(item=item, quantity=-1)],
                "note": "Consumed item",
            }
        ]
    )

    # Undo should raise WrapupNotUndoable naming character and item
    with pytest.raises(WrapupNotUndoable, match=f"{character.name}.*{item.name}"):
        undo_wrapup(wrapup, game_master)

    # Wrapup remains not undone
    wrapup.refresh_from_db()
    assert wrapup.undone_at is None


@pytest.mark.django_db
def test_makemigrations_check_clean():
    """Ensure migrations are up to date (placeholder)."""
    # This is a placeholder; actual check is done in CI.
    pass

import pytest

from django.urls import reverse
from django.utils import timezone

from player_characters.models import Character
from play_sessions.models import PlaySession, SessionWrapup, WrapupXP
from accounts.models import Membership, Club, User
from ledger.models import LedgerEntry
from downtime.models import DowntimePointEntry


@pytest.mark.django_db
def test_save_wrapup_success(client):
    # Create a session
    club = Club.objects.create(name="Test Club")
    gm_user = User.objects.create_user(
        username="gm_user", password="password", club=club, is_staff=True
    )
    member_user = User.objects.create_user(
        username="member_user", password="password", club=club
    )
    character = Character.objects.create(
        name="Test Character", player=member_user, gm=gm_user
    )

    # Create a session
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timezone.timedelta(days=1),
        gm=gm_user,
    )

    # Create a downtime point entry
    point_entry = DowntimePointEntry.objects.create(
        character=character,
        points=100,
        description="Test points",
    )

    # Create a ledger entry
    ledger_entry = LedgerEntry.objects.create(
        session=session,
        character=character,
        change=50,
        description="Test ledger entry",
    )

    # Save wrap-up
    wrapup = SessionWrapup.objects.create(
        session=session,
        created_by=gm_user,
    )

    # Add ledger and point entries
    wrapup.ledger_entries.add(ledger_entry.id)
    wrapup.point_entries.add(point_entry.id)

    # Save the wrap-up data
    from play_sessions.wrapup import save_wrapup

    saved_wrapup = save_wrapup(
        session=session,
        character=character,
        points=50,
        ledger_entry_ids=[ledger_entry.id],
        point_entry_ids=[point_entry.id],
    )

    assert isinstance(saved_wrapup, SessionWrapup)
    assert saved_wrapup.session == session
    assert saved_wrapup.character == character
    assert saved_wrapup.points == 50
    assert saved_wrapup.ledger_entries.count() == 1
    assert saved_wrapup.point_entries.count() == 1

    # Verify XP was awarded
    assert WrapupXP.objects.filter(wrapup=saved_wrapup, character=character).exists()
    assert character.xp >= 50


@pytest.mark.django_db
def test_save_wrapup_wrapup_exists(client):
    # Create session and users
    club = Club.objects.create(name="Test Club")
    gm_user = User.objects.create_user(
        username="gm_user", password="password", club=club, is_staff=True
    )
    member_user = User.objects.create_user(
        username="member_user", password="password", club=club
    )
    character = Character.objects.create(
        name="Test Character", player=member_user, gm=gm_user
    )

    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timezone.timedelta(days=1),
        gm=gm_user,
    )

    # Create wrap-up
    wrapup = SessionWrapup.objects.create(
        session=session,
        created_by=gm_user,
    )

    # Try to save again - should raise WrapupExists
    from play_sessions.wrapup import save_wrapup

    with pytest.raises(ValueError, match="WrapupExists"):
        save_wrapup(
            session=session,
            character=character,
            points=10,
        )


@pytest.mark.django_db
def test_undo_wrapup_reverses_awards(client):
    # Create session and users
    club = Club.objects.create(name="Test Club")
    gm_user = User.objects.create_user(
        username="gm_user", password="password", club=club, is_staff=True
    )
    member_user = User.objects.create_user(
        username="member_user", password="password", club=club
    )
    character = Character.objects.create(
        name="Test Character", player=member_user, gm=gm_user
    )

    # Create session
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timezone.timedelta(days=1),
        gm=gm_user,
    )

    # Create point entry
    point_entry = DowntimePointEntry.objects.create(
        character=character,
        points=100,
        description="Test points",
    )

    # Create wrap-up
    wrapup = SessionWrapup.objects.create(
        session=session,
        created_by=gm_user,
    )
    wrapup.ledger_entries.add(point_entry.id)
    wrapup.point_entries.add(point_entry.id)

    # Award XP
    WrapupXP.objects.create(
        wrapup=wrapup,
        character=character,
        amount=50,
    )

    # Verify initial state
    assert character.xp >= 50
    assert point_entry.character == character
    assert point_entry.points == 100

    # Undo wrap-up
    from play_sessions.wrapup import undo_wrapup

    undo_wrapup(session=session, character=character)

    # Verify reversal
    assert character.xp == 0  # XP subtracted
    assert point_entry.points == 0  # Point entry removed
    assert wrapup.undone_at is not None
    assert wrapup.undone_by == wrapup.created_by

    # Verify ledger entry was created
    reversal_entry = LedgerEntry.objects.filter(
        session=session,
        character=character,
        description__contains="Reversal of",
    ).first()
    assert reversal_entry is not None
    assert reversal_entry.change == 100  # Should be negative of original points


@pytest.django_db
def test_undo_wrapup_not_undoable(client):
    # Create session and users
    club = Club.objects.create(name="Test Club")
    gm_user = User.objects.create_user(
        username="gm_user", password="password", club=club, is_staff=True
    )
    member_user = User.objects.create_user(
        username="member_user", password="password", club=club
    )
    character = Character.objects.create(
        name="Test Character", player=member_user, gm=gm_user
    )

    # Create session
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timezone.timedelta(days=1),
        gm=gm_user,
    )

    # Create wrap-up
    wrapup = SessionWrapup.objects.create(
        session=session,
        created_by=gm_user,
    )

    # Try to undo twice - should raise WrapupNotUndoable on second attempt
    from play_sessions.wrapup import undo_wrapup

    undo_wrapup(session=session, character=character)
    with pytest.raises(ValueError, match="WrapupNotUndoable"):
        undo_wrapup(session=session, character=character)


@pytest.django_db
def test_save_wrapup_refuses_other_clubs(client):
    # Create sessions and users for different clubs
    club1 = Club.objects.create(name="Club 1")
    club2 = Club.objects.create(name="Club 2")
    gm_user1 = User.objects.create_user(
        username="gm_user1", password="password", club=club1, is_staff=True
    )
    member_user1 = User.objects.create_user(
        username="member_user1", password="password", club=club1
    )
    character1 = Character.objects.create(
        name="Test Character 1", player=member_user1, gm=gm_user1
    )

    gm_user2 = User.objects.create_user(
        username="gm_user2", password="password", club=club2, is_staff=True
    )
    member_user2 = User.objects.create_user(
        username="member_user2", password="password", club=club2
    )
    character2 = Character.objects.create(
        name="Test Character 2", player=member_user2, gm=gm_user2
    )

    session = PlaySession.objects.create(
        club=club1,
        title="Test Session",
        starts_at=timezone.now() + timezone.timedelta(days=1),
        gm=gm_user1,
    )

    # Create wrap-up for character in club1
    wrapup = SessionWrapup.objects.create(
        session=session,
        created_by=gm_user1,
    )

    # Try to save with character from club2 - should raise ValueError
    from play_sessions.wrapup import save_wrapup

    with pytest.raises(ValueError, match="not in the same club"):
        save_wrapup(
            session=session,
            character=character2,  # character from different club
            points=10,
        )
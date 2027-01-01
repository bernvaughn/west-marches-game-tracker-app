"""Demo data for play_sessions. Safe to run more than once."""

from datetime import timedelta

from django.utils import timezone

from accounts.models import Membership
from play_sessions.core import from_club_local
from play_sessions.feed import get_or_create_token
from play_sessions.models import (
    AttendanceHint,
    PlayerRSVP,
    PlaySession,
    SessionSettings,
)
from play_sessions.services import cancel_session
from play_sessions.services_attendance import save_attendance, set_player_rsvp


def seed(club):
    """Seed demo sessions for a club.

    Looks up sessions by (club, title) so re-runs are idempotent.
    Creates-only times are in club-local 19:00.
    """
    gm = Membership.objects.filter(club=club, user__email="gm@example.com").first()
    alice = Membership.objects.filter(club=club, user__email="alice@example.com").first()
    bob = Membership.objects.filter(club=club, user__email="bob@example.com").first()

    # Session settings: award points and calendar feed token
    settings, _ = SessionSettings.objects.get_or_create(club=club)
    if settings.award_points == 0:
        settings.award_points = 1
        settings.save(update_fields=["award_points"])
    get_or_create_token(club)

    now = timezone.now().replace(tzinfo=None)

    def club_local_19(days_from_now):
        """19:00 club-local time on the given day offset from now."""
        local = now + timedelta(days=days_from_now)
        local = local.replace(hour=19, minute=0, second=0, microsecond=0)
        return from_club_local(club, local)

    gm_user = gm.user if gm else None

    # Past sessions (with recap/attendance)
    past1_start = club_local_19(-9)
    past1_end = past1_start + timedelta(hours=3)
    session1, _ = PlaySession.objects.get_or_create(
        club=club,
        title="The Goblin Caves",
        defaults={
            "starts_at": past1_start,
            "ends_at": past1_end,
            "location": "The old goblin warren east of the ford",
            "recap": "The party cleared the upper warren and found a silver ring.",
            "notes": "First session of the campaign.",
        },
    )

    past2_start = club_local_19(-2)
    past2_end = past2_start + timedelta(hours=3)
    session2, _ = PlaySession.objects.get_or_create(
        club=club,
        title="Ruins of Karth",
        defaults={
            "starts_at": past2_start,
            "ends_at": past2_end,
            "location": "Karth ruins, three miles north",
            "recap": "",
            "notes": "Second session.",
        },
    )

    # Upcoming sessions
    upcoming1_start = club_local_19(5)
    upcoming1_end = upcoming1_start + timedelta(hours=3)
    session3, _ = PlaySession.objects.get_or_create(
        club=club,
        title="The Sunless Cellar",
        defaults={
            "starts_at": upcoming1_start,
            "ends_at": upcoming1_end,
            "location": "Cellar beneath the ruined manor",
            "recap": "",
            "notes": "Upcoming session.",
        },
    )

    upcoming2_start = club_local_19(12)
    upcoming2_end = upcoming2_start + timedelta(hours=3)
    session4, _ = PlaySession.objects.get_or_create(
        club=club,
        title="The Whispering Caves",
        defaults={
            "starts_at": upcoming2_start,
            "ends_at": upcoming2_end,
            "location": "Caves near the old well",
            "recap": "",
            "notes": "Far-future session.",
        },
    )

    frozen_start = club_local_19(8)
    frozen, _ = PlaySession.objects.get_or_create(
        club=club,
        title="The Frozen Ford",
        defaults={
            "starts_at": frozen_start,
            "ends_at": frozen_start + timedelta(hours=3),
            "location": "The ford east of the goblin warren",
            "notes": "Called off for ice.",
        },
    )
    cancel_session(frozen, "The ford is iced over. We play again next week.")

    # RSVPs (idempotent via update_or_create)
    if alice and bob:
        set_player_rsvp(session3, alice, PlayerRSVP.Answer.YES, gm_user)
        set_player_rsvp(session3, bob, PlayerRSVP.Answer.MAYBE, gm_user)
        set_player_rsvp(session1, alice, PlayerRSVP.Answer.YES, gm_user)
        set_player_rsvp(session1, bob, PlayerRSVP.Answer.YES, gm_user)
        set_player_rsvp(session2, alice, PlayerRSVP.Answer.YES, gm_user)
        set_player_rsvp(session2, bob, PlayerRSVP.Answer.YES, gm_user)

    # Attendance on past sessions (only when no rows exist yet)
    from player_characters.models import Character

    aria = Character.objects.filter(club=club, name="Aria Windrunner").first()
    borin = Character.objects.filter(club=club, name="Borin Stonefist").first()

    if session1.attendance.count() == 0 and aria and borin:
        save_attendance(session1, {aria.pk, borin.pk}, gm_user, club)

    if session2.attendance.count() == 0 and aria and borin:
        save_attendance(session2, {aria.pk, borin.pk}, gm_user, club)

    # Attendance hint for Wren on the upcoming +5 session
    wren = Character.objects.filter(club=club, name="Wren Thistledown").first()
    if wren:
        AttendanceHint.objects.get_or_create(session=session3, character=wren)


def seed_rsvp_points(club):
    """Pay the downtime points due for RSVPs. Call it after the downtime seed."""
    from . import rsvp_awards

    rsvp_awards.pay_due_rsvp_points(club)


def seed_guest_table(club):
    """Bob guest-GMs an East ford table at The Goblin Caves with one pending update for Aria."""
    from player_characters.models import Character

    from .models import SessionAttendance, SessionTable, TableUpdate
    from .table_updates import validate_payload

    gm = Membership.objects.filter(club=club, user__email="gm@example.com").first()
    bob = Membership.objects.filter(club=club, user__email="bob@example.com").first()
    session = PlaySession.objects.filter(club=club, title="The Goblin Caves").first()
    aria = Character.objects.filter(club=club, name="Aria Windrunner").first()
    if not (gm and bob and session and aria):
        return
    table, _ = SessionTable.objects.get_or_create(
        session=session,
        gm=bob.user,
        defaults={"name": "East ford", "gm_is_guest": True, "created_by": gm.user},
    )
    SessionAttendance.objects.filter(session=session, character=aria).update(table=table)
    if table.updates.exists():
        return
    payload = validate_payload(
        {
            "played": [aria.pk],
            "characters": [{"character_id": aria.pk, "xp": 150}],
            "recap": "Aria scouted the east ford and found goblin tracks.",
        },
        table,
        bob.user,
    )
    TableUpdate.objects.create(
        table=table, source=TableUpdate.Source.GUEST, proposed_by=bob.user, payload=payload
    )
    seed_sent_back_table(club)


def seed_sent_back_table(club):
    """Bob also guest-GMs a West ridge table at Ruins of Karth. Its update was sent back."""
    from player_characters.models import Character

    from . import table_updates
    from .models import SessionAttendance, SessionTable, TableUpdate

    gm = Membership.objects.filter(club=club, user__email="gm@example.com").first()
    bob = Membership.objects.filter(club=club, user__email="bob@example.com").first()
    session = PlaySession.objects.filter(club=club, title="Ruins of Karth").first()
    aria = Character.objects.filter(club=club, name="Aria Windrunner").first()
    if not (gm and bob and session and aria):
        return
    table, _ = SessionTable.objects.get_or_create(
        session=session,
        gm=bob.user,
        defaults={"name": "West ridge", "gm_is_guest": True, "created_by": gm.user},
    )
    SessionAttendance.objects.filter(session=session, character=aria).update(table=table)
    if table.updates.exists():
        return
    payload = table_updates.validate_payload(
        {
            "played": [aria.pk],
            "characters": [{"character_id": aria.pk, "xp": 100}],
            "recap": "Aria held the west ridge against a goblin raid.",
        },
        table,
        bob.user,
    )
    update = TableUpdate.objects.create(
        table=table, source=TableUpdate.Source.GUEST, proposed_by=bob.user, payload=payload
    )
    table_updates.send_back_update(
        update, gm.user, "Aria fought at the ridge for two hours. Please add her loot."
    )


def seed_rumours(club):
    """Three open rumours and one closed one, with interest from two players."""
    from map.models import Location
    from quests.models import Quest

    from .models import Rumour, RumourInterest

    gm = Membership.objects.filter(club=club, user__email="gm@example.com").first()
    shrine = Location.objects.filter(tile__map__club=club, name="Sunken Shrine").first()
    quest = Quest.objects.filter(club=club, name="Maps for the Cartographer").first()
    rows = [
        ("Lights burn in the Sunken Shrine after dark.", {"location": shrine}, False),
        ("The cartographer pays well for new maps.", {"quest": quest}, False),
        ("A wolf pack prowls the north road.", {}, False),
        ("A merchant lost a chest of silver at the ford.", {}, True),
    ]
    made = []
    for text, links, closed in rows:
        rumour, _ = Rumour.objects.get_or_create(
            club=club,
            text=text,
            defaults={"created_by": gm.user if gm else None, "closed": closed, **links},
        )
        made.append(rumour)
    for email in ("alice@example.com", "bob@example.com"):
        member = Membership.objects.filter(club=club, user__email=email).first()
        if member:
            RumourInterest.objects.get_or_create(rumour=made[0], membership=member)


def seed_wrapup(club):
    """Save a wrap-up for Ruins of Karth: attendance, XP and loot."""
    from items.models import Item
    from ledger.services import Line
    from map.models import HexMap, Location
    from player_characters.models import Character

    from .wrapup import WrapupData, save_wrapup

    gm = Membership.objects.filter(club=club, user__email="gm@example.com").first()
    session = PlaySession.objects.filter(club=club, title="Ruins of Karth").first()
    aria = Character.objects.filter(club=club, name="Aria Windrunner").first()
    borin = Character.objects.filter(club=club, name="Borin Stonefist").first()
    pelt = Item.objects.filter(club=club, name="Wolf pelt").first()
    hex_map = HexMap.objects.filter(club=club, name="The Marches").first()
    shrine = Location.objects.filter(tile__map__club=club, name="Sunken Shrine").first()
    if not (gm and session and aria and borin and pelt and hex_map and shrine):
        return
    if session.wrapups.filter(undone_at__isnull=True).exists():
        return
    save_wrapup(
        session,
        gm.user,
        WrapupData(
            played={aria: True, borin: True},
            recap="The party fought wolves in the ruins and split a hoard of coins.",
            xp={aria: 300, borin: 300},
            loot={
                aria: [Line(coins=1500), Line(pelt, 2)],
                borin: [Line(coins=1500)],
            },
            visits=[(hex_map, 0, 0), (hex_map, 0, 1)],
            map_credits=[(shrine, "explored")],
        ),
    )


def seed_session_guest(club):
    """Bob is the named guest GM for The Sunless Cellar."""
    from .models import SessionGuestGM

    gm = Membership.objects.filter(club=club, user__email="gm@example.com").first()
    bob = Membership.objects.filter(club=club, user__email="bob@example.com").first()
    session = PlaySession.objects.filter(club=club, title="The Sunless Cellar").first()
    if gm and bob and session:
        SessionGuestGM.objects.get_or_create(
            session=session, membership=bob, defaults={"added_by": gm.user}
        )

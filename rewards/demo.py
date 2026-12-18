"""Demo data for rewards. Safe to run more than once."""

from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from accounts.models import Membership
from items.models import Item
from ledger.services import Line
from play_sessions.core import to_club_local
from play_sessions.models import PlayerRSVP, PlaySession
from play_sessions.services_attendance import save_attendance, set_player_rsvp
from player_characters.models import Character

from .grant import grant_request
from .models import RewardRequest
from .services import create_request

SESSION_TITLE = "The Drowned Mill"


def seed(club):
    """Seed one played session with one open and one granted reward request."""
    gm = Membership.objects.filter(club=club, user__email="gm@example.com").first()
    alice = Membership.objects.filter(club=club, user__email="alice@example.com").first()
    bob = Membership.objects.filter(club=club, user__email="bob@example.com").first()
    aria = Character.objects.filter(club=club, name="Aria Windrunner").first()
    borin = Character.objects.filter(club=club, name="Borin Stonefist").first()
    torch = Item.objects.filter(club=club, name="Torch").first()
    pelt = Item.objects.filter(club=club, name="Wolf pelt").first()
    if not all((gm, alice, bob, aria, borin, torch, pelt)):
        return

    # Rewards only count for sessions from SESSION_REWARDS_START on.
    starts_at = max(timezone.now() - timedelta(days=1), settings.SESSION_REWARDS_START)
    session, _ = PlaySession.objects.get_or_create(
        club=club,
        title=SESSION_TITLE,
        defaults={
            "starts_at": starts_at,
            "ends_at": starts_at + timedelta(hours=3),
            "location": "The flooded mill by the river",
            "notes": "Third session.",
        },
    )
    if not session.attendance.exists():
        set_player_rsvp(session, alice, PlayerRSVP.Answer.YES, gm.user)
        set_player_rsvp(session, bob, PlayerRSVP.Answer.YES, gm.user)
        save_attendance(session, {aria.pk, borin.pk}, gm.user, club)

    # Aria asks for loot only, so her XP stays open and the to-do row shows.
    if not RewardRequest.objects.filter(character=aria, session=session).exists():
        create_request(
            aria,
            aria.owner,
            session,
            lines=[(pelt, "", 1), (torch, "", 2)],
            coins=250,
            ask_loot=True,
            ask_xp=False,
            xp=None,
            ask_points=False,
            points=None,
            source="Found in the mill cellar",
        )

    if not RewardRequest.objects.filter(character=borin, session=session).exists():
        request = create_request(
            borin,
            borin.owner,
            session,
            lines=[(torch, "", 1)],
            coins=100,
            ask_loot=True,
            ask_xp=True,
            xp=150,
            ask_points=False,
            points=None,
            source="Found in the mill cellar",
        )
        grant_request(
            request,
            by=gm.user,
            lines=[Line(item=torch, quantity=1)],
            coins=100,
            xp=150,
            points=0,
            note="Granted at the table.",
            date=to_club_local(club, session.starts_at).date(),
        )

"""Slice C of admin club scoping: sessions, rewards, play tracker, pets, goals, player items."""

from types import SimpleNamespace

import pytest
from django.utils import timezone

from accounts.models import Membership, Message, User
from core.tests.admin_club_scope import assert_club_scoped
from goals.models import ClubGoal, GoalGift, GoalGiftItem, GoalItemNeed, GoalReward
from items.models import Item
from pets.models import Pet, PetHistory
from play_sessions.models import (
    AttendanceChange,
    AttendanceHint,
    PlayerRSVP,
    PlaySession,
    Rumour,
    RumourInterest,
    SessionAttendance,
    SessionAward,
    SessionRsvpAward,
    SessionSettings,
    SessionTable,
    SessionWrapup,
    TableUpdate,
    WrapupXP,
)
from play_tracker.models import PlayCopy, PlayCopyChange, RosterRow
from player_characters.models import Character
from player_items.models import PlayerItem, PlayerItemChange, PlayerNotice
from rewards.models import (
    OutsideRewardsDismissal,
    RewardGrant,
    RewardMark,
    RewardRequest,
    RewardRequestLine,
    SelfXP,
)
from shops.models import Shop

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1052")]


def _ctx(club, tag):
    """Make the parents a row in ``club`` needs; ``tag`` keeps names unique."""
    user = User.objects.create_user(f"{tag}@example.com", password="pw", display_name=tag)
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, owner=membership, name=f"Hero {tag}")
    session = PlaySession.objects.create(
        club=club, title=f"Session {tag}", starts_at=timezone.now()
    )
    return SimpleNamespace(
        club=club,
        membership=membership,
        character=character,
        session=session,
        table=SessionTable.objects.create(session=session, name=f"Table {tag}"),
        wrapup=SessionWrapup.objects.create(session=session, created_by=user),
        rumour=Rumour.objects.create(club=club, text=f"Rumour {tag}"),
        request=RewardRequest.objects.create(
            club=club,
            character=character,
            session=session,
            message=Message.objects.create(club=club, sender=membership, body="Hi"),
        ),
        goal=ClubGoal.objects.create(club=club, name=f"Goal {tag}"),
        item=Item.objects.create(club=club, name=f"Rope {tag}", value_cp=100),
    )


def _gift(c):
    return GoalGift.objects.create(goal=c.goal, character=c.character)


def _pet(c):
    return Pet.objects.create(character=c.character, name="Rex", kind="dog", symbol="D")


def _play_copy(c):
    return PlayCopy.objects.create(character=c.character, name="Copy")


BUILDERS = {
    "PlayerRSVP": lambda c: PlayerRSVP.objects.create(
        session=c.session, member=c.membership, answer="yes"
    ),
    "AttendanceHint": lambda c: AttendanceHint.objects.create(
        session=c.session, character=c.character
    ),
    "SessionAttendance": lambda c: SessionAttendance.objects.create(
        session=c.session, character=c.character, played=True
    ),
    "AttendanceChange": lambda c: AttendanceChange.objects.create(
        session=c.session, character=c.character, new_played=True
    ),
    "SessionAward": lambda c: SessionAward.objects.create(
        session=c.session, character=c.character, points=1
    ),
    "SessionRsvpAward": lambda c: SessionRsvpAward.objects.create(
        session=c.session, character=c.character
    ),
    "SessionSettings": lambda c: SessionSettings.objects.create(club=c.club),
    "RumourInterest": lambda c: RumourInterest.objects.create(
        rumour=c.rumour, membership=c.membership
    ),
    "SessionTable": lambda c: c.table,
    "TableUpdate": lambda c: TableUpdate.objects.create(table=c.table),
    "SessionWrapup": lambda c: c.wrapup,
    "WrapupXP": lambda c: WrapupXP.objects.create(
        wrapup=c.wrapup, character=c.character, amount=10
    ),
    "RewardRequestLine": lambda c: RewardRequestLine.objects.create(request=c.request, text="x"),
    "RewardGrant": lambda c: RewardGrant.objects.create(
        request=c.request,
        character=c.character,
        session=c.session,
        created_by=c.membership.user,
    ),
    "RewardMark": lambda c: RewardMark.objects.create(
        character=c.character, session=c.session, reward="xp"
    ),
    "OutsideRewardsDismissal": lambda c: OutsideRewardsDismissal.objects.create(
        character=c.character
    ),
    "SelfXP": lambda c: SelfXP.objects.create(
        character=c.character, session=c.session, kind="added", amount=5
    ),
    "PlayCopy": _play_copy,
    "PlayCopyChange": lambda c: PlayCopyChange.objects.create(play_copy=_play_copy(c), kind="hp"),
    "RosterRow": lambda c: RosterRow.objects.create(session=c.session, character=c.character),
    "Pet": _pet,
    "PetHistory": lambda c: PetHistory.objects.create(pet=_pet(c), kind="awarded"),
    "GoalItemNeed": lambda c: GoalItemNeed.objects.create(goal=c.goal, item=c.item),
    "GoalReward": lambda c: GoalReward.objects.create(
        goal=c.goal, kind="shop", shop=Shop.objects.create(club=c.club, name="Shop")
    ),
    "GoalGift": _gift,
    "GoalGiftItem": lambda c: GoalGiftItem.objects.create(gift=_gift(c), item=c.item),
    "PlayerItem": lambda c: PlayerItem.objects.create(
        club=c.club, character=c.character, name="Lamp", name_key="lamp", quantity=1
    ),
    "PlayerItemChange": lambda c: PlayerItemChange.objects.create(
        club=c.club, character=c.character, kind="added"
    ),
    "PlayerNotice": lambda c: PlayerNotice.objects.create(
        membership=c.membership, club=c.club, kind="generic", text="Hi"
    ),
}


@pytest.mark.parametrize("name", sorted(BUILDERS))
def test_slice_c_admin_is_club_scoped(name, login, site_admin, club, other_club):
    build = BUILDERS[name]
    obj = build(_ctx(club, "a"))
    other_obj = build(_ctx(other_club, "b"))
    assert_club_scoped(login(site_admin), obj, club, other_obj)


def test_club_filtered_changelist_does_not_query_per_row(
    login, site_admin, club, django_assert_max_num_queries
):
    for tag in ("a", "b", "c"):
        BUILDERS["PlayCopyChange"](_ctx(club, tag))
    client = login(site_admin)
    with django_assert_max_num_queries(20):
        response = client.get(
            "/admin/play_tracker/playcopychange/",
            {"play_copy__character__club__id__exact": club.pk},
        )
    assert response.status_code == 200

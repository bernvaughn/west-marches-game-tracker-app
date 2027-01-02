from datetime import timedelta

import pytest
from django.test import override_settings
from django.utils import timezone

from accounts.models import Message
from character_options.models import CharacterClass
from character_options.services import seed_default_options
from downtime.models import DowntimePointEntry
from items.models import Item
from ledger.models import LedgerEntry
from play_sessions.models import (
    PlaySession,
    SessionAttendance,
    SessionAward,
    SessionWrapup,
    WrapupXP,
)
from player_characters.models import Character
from rewards import states
from rewards.models import RewardGrant, RewardMark, SelfXP
from starting_equipment.models import (
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentTemplate,
)
from starting_equipment.services import claim_starting_equipment

pytestmark = [pytest.mark.django_db, pytest.mark.story("U699")]


def get(club, character, session):
    return states.states_for(club, [(character.pk, session.pk)])[(character.pk, session.pk)]


def award_entry(club, character, **kw):
    return LedgerEntry.objects.create(
        club=club, character=character, kind=LedgerEntry.Kind.AWARD, **kw
    )


def point_entry(character):
    return DowntimePointEntry.objects.create(
        character=character, delta=1, kind=DowntimePointEntry.Kind.AWARD
    )


def wrapup(session, user, **kw):
    return SessionWrapup.objects.create(session=session, created_by=user, **kw)


def only(row, reward):
    """Assert that only `reward` is awarded; the others stay open."""
    for name in ("loot", "xp", "points"):
        expected = states.AWARDED if name == reward else states.OPEN
        assert getattr(row, name).state == expected, name


def test_everything_open_by_default(club, character, played_session):
    row = get(club, character, played_session)
    assert row.loot.state == row.xp.state == row.points.state == states.OPEN
    assert row.any_open


def test_wrapup_loot(club, character, played_session, game_master):
    w = wrapup(played_session, game_master)
    w.ledger_entries.add(award_entry(club, character))
    only(get(club, character, played_session), states.LOOT)


def test_wrapup_points(club, character, played_session, game_master):
    w = wrapup(played_session, game_master)
    w.point_entries.add(point_entry(character))
    only(get(club, character, played_session), states.POINTS)


def test_wrapup_xp(club, character, played_session, game_master):
    w = wrapup(played_session, game_master)
    WrapupXP.objects.create(wrapup=w, character=character, amount=100)
    only(get(club, character, played_session), states.XP)


def test_session_award(club, character, played_session):
    SessionAward.objects.create(session=played_session, character=character, points=1)
    only(get(club, character, played_session), states.POINTS)


def test_award_on_session_day(club, character, played_session):
    day = played_session.starts_at.date()
    award_entry(club, character, date=day)
    only(get(club, character, played_session), states.LOOT)


def test_award_on_other_day_does_not_count(club, character, played_session):
    award_entry(club, character, date=played_session.starts_at.date() - timedelta(days=3))
    assert get(club, character, played_session).loot.state == states.OPEN


def test_undone_wrapup_does_not_count(club, character, played_session, game_master):
    w = wrapup(played_session, game_master, undone_at=timezone.now(), undone_by=game_master)
    w.ledger_entries.add(award_entry(club, character, date=timezone.localdate() - timedelta(30)))
    WrapupXP.objects.create(wrapup=w, character=character, amount=100)
    assert get(club, character, played_session).any_open
    assert get(club, character, played_session).xp.state == states.OPEN


def test_grant_loot_points_xp(club, character, played_session, reward_request, game_master):
    grant = RewardGrant.objects.create(
        request=reward_request,
        character=character,
        session=played_session,
        xp=300,
        created_by=game_master,
    )
    assert get(club, character, played_session).xp.state == states.AWARDED
    assert get(club, character, played_session).loot.state == states.REQUESTED
    grant.ledger_entries.add(
        award_entry(club, character, date=timezone.localdate() - timedelta(30))
    )
    grant.point_entries.add(point_entry(character))
    row = get(club, character, played_session)
    assert (row.loot.state, row.xp.state, row.points.state) == (states.AWARDED,) * 3


def test_undone_grant_does_not_count(club, character, played_session, reward_grant, game_master):
    reward_grant.undone_at = timezone.now()
    reward_grant.undone_by = game_master
    reward_grant.save()
    assert get(club, character, played_session).xp.state != states.AWARDED


def test_self_xp(club, character, played_session):
    SelfXP.objects.create(character=character, session=played_session, amount=50)
    only(get(club, character, played_session), states.XP)


def test_open_request_marks_only_asked_rewards(club, character, played_session, reward_request):
    row = get(club, character, played_session)
    assert row.loot.state == states.REQUESTED
    assert row.loot.request_id == reward_request.pk
    assert row.xp.state == states.REQUESTED
    assert row.points.state == states.OPEN


def test_declined_request_is_nothing_with_note(club, character, played_session, declined_request):
    row = get(club, character, played_session)
    assert row.loot.state == states.NOTHING
    assert row.loot.note == "The table kept that one."
    assert row.xp.state == states.OPEN


def test_handled_request_without_evidence_is_nothing(
    club, character, played_session, reward_request
):
    Message.objects.filter(pk=reward_request.message_id).update(status=Message.Status.HANDLED)
    assert get(club, character, played_session).loot.state == states.NOTHING


def test_mark_is_nothing(club, character, played_session):
    RewardMark.objects.create(
        character=character, session=played_session, reward=RewardMark.Reward.XP
    )
    row = get(club, character, played_session)
    assert row.xp.state == states.NOTHING
    assert row.loot.state == states.OPEN


def test_awarded_wins_over_requested(club, character, played_session, reward_request):
    SelfXP.objects.create(character=character, session=played_session, amount=5)
    row = get(club, character, played_session)
    assert row.xp.state == states.AWARDED
    assert row.loot.state == states.REQUESTED


def test_downtime_off(club, character, played_session):
    club.disabled_features = ["downtime"]
    club.save()
    row = get(club, character, played_session)
    assert row.points is None
    RewardMark.objects.create(character=character, session=played_session, reward="loot")
    RewardMark.objects.create(character=character, session=played_session, reward="xp")
    assert not get(club, character, played_session).any_open


def test_is_tracked(club):
    with override_settings(SESSION_REWARDS_START=timezone.now()):
        before = PlaySession(club=club, starts_at=timezone.now() - timedelta(hours=1))
        after = PlaySession(club=club, starts_at=timezone.now() + timedelta(hours=1))
        assert not states.is_tracked(before)
        assert states.is_tracked(after)


def test_played_sessions(club, character, played_session):
    now = timezone.now()
    older = PlaySession.objects.create(club=club, title="Old", starts_at=now - timedelta(days=9))
    absent = PlaySession.objects.create(club=club, title="Absent", starts_at=now - timedelta(2))
    cancelled = PlaySession.objects.create(
        club=club, title="Off", starts_at=now - timedelta(3), cancelled=True
    )
    future = PlaySession.objects.create(club=club, title="Next", starts_at=now + timedelta(2))
    SessionAttendance.objects.create(session=older, character=character, played=True)
    SessionAttendance.objects.create(session=absent, character=character, played=False)
    SessionAttendance.objects.create(session=cancelled, character=character, played=True)
    SessionAttendance.objects.create(session=future, character=character, played=True)
    result = states.played_sessions(club, [character.pk, 0])
    assert result[character.pk] == [played_session, older]
    assert result[0] == []


def test_session_rows(club, character, played_session, player):
    other = Character.objects.create(club=club, owner=character.owner, name="Bryn")
    SessionAttendance.objects.create(session=played_session, character=other, played=True)
    rows = states.session_rows(played_session)
    assert [r.character_id for r in rows] == [character.pk, other.pk]
    played_session.cancelled = True
    assert states.session_rows(played_session) == []


def test_query_count_is_fixed(
    club, character, played_session, game_master, django_assert_max_num_queries
):
    now = timezone.now()
    sessions = [played_session]
    sessions.append(
        PlaySession.objects.create(club=club, title="Two", starts_at=now - timedelta(5))
    )
    characters = [character] + [
        Character.objects.create(club=club, owner=character.owner, name=f"C{i}") for i in range(9)
    ]
    pairs = []
    for c in characters:
        for s in sessions:
            pairs.append((c.pk, s.pk))
            w = wrapup(s, game_master) if not s.wrapups.exists() else s.wrapups.first()
            w.ledger_entries.add(award_entry(club, c))
            WrapupXP.objects.get_or_create(wrapup=w, character=c, defaults={"amount": 1})
            SessionAward.objects.create(session=s, character=c, points=1)
            SelfXP.objects.create(character=c, session=s, amount=1)
            RewardMark.objects.create(character=c, session=s, reward="loot")
    limit = 14
    with django_assert_max_num_queries(limit):
        states.states_for(club, pairs[:1])
    with django_assert_max_num_queries(limit):
        assert len(states.states_for(club, pairs)) == 20


@pytest.mark.parametrize(
    "note",
    [
        "Starting equipment",
        "Starting equipment (gold instead of class kit)",
        "Starting equipment: Rope",
        "Magic starting item",
    ],
)
def test_starting_gear_only_does_not_count(club, character, played_session, note):
    day = played_session.starts_at.date()
    award_entry(club, character, date=day, note=note)
    assert get(club, character, played_session).loot.state == states.OPEN


def test_starting_gear_plus_hand_award_on_same_day_is_awarded(club, character, played_session):
    day = played_session.starts_at.date()
    award_entry(club, character, date=day, note="Starting equipment")
    award_entry(club, character, date=day, note="Goblin hoard")
    assert get(club, character, played_session).loot.state == states.AWARDED


def test_starting_gear_plus_wrapup_loot_on_same_day_is_awarded(
    club, character, played_session, game_master
):
    day = played_session.starts_at.date()
    award_entry(club, character, date=day, note="Magic starting item")
    w = wrapup(played_session, game_master)
    w.ledger_entries.add(award_entry(club, character, date=day))
    assert get(club, character, played_session).loot.state == states.AWARDED


def test_real_claim_starting_equipment_does_not_count(club, character, game_master):
    """Real claim_starting_equipment grants should not mark session loot as awarded."""
    seed_default_options(club)
    template = StartingEquipmentTemplate.objects.create(
        club=club, name="Test Template", is_active=True, description="Test"
    )
    fighter_class = CharacterClass.objects.get(club=club, name="Fighter")
    entry = StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=fighter_class,
        min_level=1,
        max_level=20,
        coins_cp=1000,
    )
    item = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    StartingEquipmentClassLine.objects.create(
        class_entry=entry, item=item, quantity=1, is_choice=False
    )
    character.char_class = "Fighter"
    character.class_option = fighter_class
    character.save()

    # Create a session that starts today (same club day as the claim)
    session = PlaySession.objects.create(club=club, title="Test Session", starts_at=timezone.now())
    SessionAttendance.objects.create(session=session, character=character, played=True)

    seed_default_options(club)
    claim_starting_equipment(character, template, None)
    assert get(club, character, session).loot.state == states.OPEN

    # Verify the claim wrote a ledger entry on the session's club day
    club_day = session.starts_at.date()
    ledger_entries = LedgerEntry.objects.filter(
        club=club,
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        date=club_day,
    )
    assert ledger_entries.exists()
    assert ledger_entries.first().date == club_day

    award_entry(club, character, date=club_day, note="Goblin hoard")
    assert get(club, character, session).loot.state == states.AWARDED

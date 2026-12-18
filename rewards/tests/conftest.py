from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Message
from ledger.models import LedgerEntry, LedgerLine
from play_sessions.models import PlaySession, SessionAttendance
from rewards.models import RewardGrant, RewardRequest, RewardRequestLine


@pytest.fixture
def played_session(club, character):
    session = PlaySession.objects.create(
        club=club, title="Goblin cave", starts_at=timezone.now() - timedelta(days=1)
    )
    SessionAttendance.objects.create(session=session, character=character, played=True)
    return session


@pytest.fixture
def make_reward_request(club):
    def _make(character, session, status=Message.Status.OPEN, **fields):
        message = Message.objects.create(
            club=club,
            sender=character.owner,
            character=character,
            body="Rewards earned in play.",
            kind=Message.Kind.REWARD_REQUEST,
            status=status,
        )
        return RewardRequest.objects.create(
            club=club, message=message, character=character, session=session, **fields
        )

    return _make


@pytest.fixture
def reward_request(make_reward_request, character, played_session, item):
    request = make_reward_request(
        character,
        played_session,
        ask_loot=True,
        ask_xp=True,
        coins=500,
        source="Goblin cave",
    )
    RewardRequestLine.objects.create(request=request, item=item, quantity=2)
    RewardRequestLine.objects.create(request=request, text="Silver locket", quantity=1)
    return request


@pytest.fixture
def declined_request(make_reward_request, character, played_session, game_master):
    return make_reward_request(
        character,
        played_session,
        status=Message.Status.CLOSED,
        ask_loot=True,
        decline_note="The table kept that one.",
        decided_by=game_master,
        decided_at=timezone.now(),
    )


@pytest.fixture
def reward_grant(reward_request, game_master, club, item):
    entry = LedgerEntry.objects.create(
        club=club,
        character=reward_request.character,
        kind=LedgerEntry.Kind.AWARD,
        created_by=game_master,
        source_message=reward_request.message,
    )
    LedgerLine.objects.create(entry=entry, item=item, quantity=2, coins=500)
    grant = RewardGrant.objects.create(
        request=reward_request,
        character=reward_request.character,
        session=reward_request.session,
        xp=300,
        created_by=game_master,
    )
    grant.ledger_entries.add(entry)
    Message.objects.filter(pk=reward_request.message_id).update(status=Message.Status.HANDLED)
    return grant

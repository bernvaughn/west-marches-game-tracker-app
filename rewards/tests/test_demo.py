import pytest
from django.core.management import call_command

from accounts.models import Message
from ledger.models import LedgerEntry
from play_sessions.models import PlaySession
from player_characters.models import Character
from rewards import demo, states
from rewards.models import RewardGrant, RewardRequest
from rewards.todo import reward_rows

pytestmark = pytest.mark.django_db


def counts():
    return [
        m.objects.count() for m in (RewardRequest, RewardGrant, Message, LedgerEntry, PlaySession)
    ]


@pytest.mark.story("U701")
@pytest.mark.story("U705")
def test_seed_twice_makes_one_open_and_one_granted_request():
    call_command("seed_demo")
    first = counts()
    call_command("seed_demo")
    assert counts() == first
    assert RewardRequest.objects.filter(message__status=Message.Status.OPEN).count() == 1
    assert RewardRequest.objects.exclude(message__status=Message.Status.OPEN).count() == 1
    assert RewardGrant.objects.filter(undone_at__isnull=True).count() == 1


@pytest.mark.story("U702")
def test_aria_has_an_open_reward_and_alice_sees_the_row():
    call_command("seed_demo")
    aria = Character.objects.get(name="Aria Windrunner")
    session = PlaySession.objects.get(title=demo.SESSION_TITLE)
    assert states.is_tracked(session)
    rewards = states.states_for(aria.club, [(aria.pk, session.pk)])[(aria.pk, session.pk)]
    assert rewards.xp.state == states.OPEN
    labels = [r["label"] for r in reward_rows(None, aria.club, aria, aria.owner)]
    assert f"Check your rewards from {demo.SESSION_TITLE}" in labels

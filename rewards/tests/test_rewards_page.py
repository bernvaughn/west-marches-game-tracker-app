from datetime import timedelta

import pytest
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from play_sessions.models import PlaySession, SessionAttendance
from rewards import states
from rewards.models import OutsideRewardsDismissal, RewardMark, SelfXP

pytestmark = [pytest.mark.django_db]


@pytest.fixture(autouse=True)
def tracked_everything():
    with override_settings(SESSION_REWARDS_START=timezone.now().replace(year=2000)):
        yield


def page(character):
    return reverse("rewards:character_rewards", args=["club-a", character.pk])


def nothing(character, session):
    return reverse("rewards:mark_nothing", args=["club-a", character.pk, session.pk])


@pytest.mark.story("U702")
def test_owner_sees_states_and_buttons(login, player, character, played_session):
    html = login(player).get(page(character)).content.decode()
    assert "Goblin cave" in html
    assert "Open" in html
    assert "Ask for it" in html
    assert "Nothing to record" in html
    assert "Nothing more from this session" in html
    assert f"session={played_session.pk}&amp;reward=loot" in html


@pytest.mark.story("U702")
def test_non_owner_gets_404(login, other_player, character):
    assert login(other_player).get(page(character)).status_code == 404


@pytest.mark.story("U702")
def test_mark_one_reward(login, player, character, played_session):
    client = login(player)
    response = client.post(nothing(character, played_session), {"reward": "loot"})
    assert response.status_code == 302
    assert RewardMark.objects.filter(character=character, reward="loot").count() == 1
    row = states.states_for(played_session.club, [(character.pk, played_session.pk)])[
        (character.pk, played_session.pk)
    ]
    assert row.loot.state == states.NOTHING
    assert row.xp.state == states.OPEN


@pytest.mark.story("U702")
def test_mark_all_open_rewards(login, player, character, played_session):
    login(player).post(nothing(character, played_session), {"reward": "all"})
    assert RewardMark.objects.filter(character=character, session=played_session).count() >= 2


@pytest.mark.story("U702")
def test_bad_reward_is_refused(login, player, character, played_session):
    response = login(player).post(nothing(character, played_session), {"reward": "gold"})
    assert response.status_code == 400


@pytest.mark.story("U702")
def test_mark_for_unplayed_session_is_404(login, player, club, character):
    other = PlaySession.objects.create(
        club=club, title="Skipped", starts_at=timezone.now() - timedelta(days=3)
    )
    assert login(player).post(nothing(character, other), {"reward": "all"}).status_code == 404


@pytest.mark.story("U702")
def test_decline_note_shows(login, player, character, declined_request):
    html = login(player).get(page(character)).content.decode()
    assert "Declined: The table kept that one." in html


@pytest.mark.story("U702")
def test_past_sessions_page_at_twenty(login, player, club, character):
    for n in range(25):
        session = PlaySession.objects.create(
            club=club, title=f"Old run {n}", starts_at=timezone.now() - timedelta(days=n + 1)
        )
        SessionAttendance.objects.create(session=session, character=character, played=True)
    client = login(player)
    first = client.get(page(character)).content.decode()
    assert first.count("Ask</a>") == 20
    second = client.get(page(character) + "?page=2").content.decode()
    assert second.count("Ask</a>") == 4


@pytest.mark.story("U703")
def test_before_block_and_dismiss(login, player, character):
    client = login(player)
    assert 'id="before"' in client.get(page(character)).content.decode()
    url = reverse("rewards:outside_dismiss", args=["club-a", character.pk])
    assert client.post(url).status_code == 302
    dismissal = OutsideRewardsDismissal.objects.get(character=character)
    assert dismissal.dismissed_at.date() == timezone.localdate()
    assert 'id="before"' not in client.get(page(character)).content.decode()


@pytest.mark.story("U703")
def test_before_block_hides_after_outside_request(login, player, character, make_reward_request):
    make_reward_request(character, None, ask_loot=True)
    assert 'id="before"' not in login(player).get(page(character)).content.decode()


@pytest.mark.story("U702")
def test_add_xp_writes_self_xp_for_latest_session(login, player, character, played_session):
    character.xp = 0
    character.save(update_fields=["xp"])
    url = reverse("characters:xp_add", args=["club-a", character.pk])
    assert login(player).post(url, {"xp": 300}).status_code == 302
    entry = SelfXP.objects.get(character=character)
    assert (entry.amount, entry.session_id) == (300, played_session.pk)
    row = states.states_for(played_session.club, [(character.pk, played_session.pk)])[
        (character.pk, played_session.pk)
    ]
    assert row.xp.state == states.AWARDED

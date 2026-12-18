import traceback
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.db import connection
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, Message
from play_sessions.models import PlaySession, SessionAttendance
from player_characters.models import Character
from rewards.models import OutsideRewardsDismissal, RewardMark
from rewards.todo import reward_rows

pytestmark = [pytest.mark.django_db]

LONG_AGO = timezone.now().replace(year=2000)


@pytest.fixture(autouse=True)
def tracked_everything():
    with override_settings(SESSION_REWARDS_START=LONG_AGO):
        yield


def rows_for(club, player, character):
    membership = Membership.objects.get(user=player, club=club)
    request = SimpleNamespace(club=club, membership=membership, user=player)
    return {r["key"]: r for r in reward_rows(request, club, character, membership)}


@pytest.mark.story("U702")
def test_session_row_for_open_reward(club, player, character, played_session):
    row = rows_for(club, player, character)["rewards_session"]
    assert row["label"] == "Check your rewards from Goblin cave"
    assert "loot" in row["detail"]
    assert not row["done"]


@pytest.mark.story("U702")
def test_no_session_row_when_nothing_is_open(club, player, character, played_session):
    for reward in ("loot", "xp", "points"):
        RewardMark.objects.create(character=character, session=played_session, reward=reward)
    assert "rewards_session" not in rows_for(club, player, character)


@pytest.mark.story("U702")
def test_no_session_row_when_latest_is_untracked(club, player, character, played_session):
    with override_settings(SESSION_REWARDS_START=timezone.now()):
        assert "rewards_session" not in rows_for(club, player, character)


@pytest.mark.story("U702")
def test_only_the_latest_session_counts(club, player, character, played_session):
    newer = PlaySession.objects.create(
        club=club, title="Newer", starts_at=timezone.now() - timedelta(hours=2)
    )
    SessionAttendance.objects.create(session=newer, character=character, played=True)
    for reward in ("loot", "xp", "points"):
        RewardMark.objects.create(character=character, session=newer, reward=reward)
    assert "rewards_session" not in rows_for(club, player, character)


@pytest.mark.story("U702")
def test_no_rows_for_dead_or_archived(club, player, character, played_session):
    character.died_on = timezone.localdate()
    character.save(update_fields=["died_on"])
    assert rows_for(club, player, character) == {}


@pytest.mark.story("U703")
def test_outside_row_until_dismissed(club, player, character):
    row = rows_for(club, player, character)["rewards_outside"]
    assert row["url"].endswith("#before")
    OutsideRewardsDismissal.objects.create(character=character)
    assert "rewards_outside" not in rows_for(club, player, character)


@pytest.mark.story("U703")
@pytest.mark.parametrize("status", [Message.Status.OPEN, Message.Status.CLOSED])
def test_outside_row_hides_after_any_outside_request(
    club, player, character, make_reward_request, status
):
    make_reward_request(character, None, status=status, ask_loot=True)
    assert "rewards_outside" not in rows_for(club, player, character)


def _characters(club, player, count):
    membership = Membership.objects.get(user=player, club=club)
    made = []
    for n in range(count):
        c = Character.objects.create(club=club, owner=membership, name=f"Hero {n}")
        session = PlaySession.objects.create(
            club=club, title=f"Run {n}", starts_at=timezone.now() - timedelta(days=n + 1)
        )
        SessionAttendance.objects.create(session=session, character=c, played=True)
        made.append(c)
    return made


def _is_rewards_code(path):
    return "/rewards/" in path and "/tests/" not in path


def _count_reward_queries(client, url):
    seen = []

    def wrapper(execute, sql, params, many, context):
        if any(_is_rewards_code(f.filename) for f in traceback.extract_stack()):
            seen.append(sql)
        return execute(sql, params, many, context)

    client.get(url)
    with connection.execute_wrapper(wrapper):
        assert client.get(url).status_code == 200
    return len(seen)


@pytest.mark.story("U702")
@pytest.mark.parametrize(
    ("name", "extra"), [("accounts:dashboard_partial", ["ready"]), ("characters:todo_badges", [])]
)
def test_reward_queries_do_not_grow_with_characters(club, player, login, name, extra):
    client = login(player)
    url = reverse(name, args=[club.slug, *extra])
    _characters(club, player, 1)
    one = _count_reward_queries(client, url)
    _characters(club, player, 2)
    assert _count_reward_queries(client, url) == one


@pytest.mark.story("U702")
def test_full_dashboard_loads_reward_rows_in_a_fragment(
    club, player, character, played_session, login
):
    client = login(player)
    page = client.get(reverse("accounts:player_dashboard", args=[club.slug])).content.decode()
    assert "Check your rewards from" not in page
    assert 'hx-trigger="load"' in page
    fragment = client.get(reverse("accounts:dashboard_partial", args=[club.slug, "ready"]))
    assert "Check your rewards from Goblin cave" in fragment.content.decode()
